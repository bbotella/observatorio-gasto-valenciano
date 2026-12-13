# Segunda revisión independiente de dos muestras (13-12-2026)

Dos muestras que había clasificado un solo revisor se han clasificado otra vez sin ver la primera clasificación, para medir el acuerdo entre revisores y comprobar si la precisión se sostiene.

## Conclusión

| Muestra | Acuerdo bruto | Kappa de Cohen | Precisión rev. 1 | Precisión rev. 2 | Consenso (ambos) |
|---|---:|---:|---:|---:|---:|
| A. `criterios_subjetivos` (n = 30) | 86,7 % (26/30) | 0,53 (IC 95 % bootstrap 0,00–0,89) | 23,3 % (7/30) | 10,0 % (3/30) | 10,0 % (3/30) |
| A, solo `criterios_subjetivos_depurado` (n = 15) | 73,3 % (11/15) | 0,44 | 46,7 % (7/15) | 20,0 % (3/15) | 20,0 % (3/15) |
| B. `linea_directa_recurrente` (n = 30) | 0 % (0/30) | 0 (degenerado) | 100 % (30/30) | 0 % (0/30) | 0 % |

- **A, indicador general (peso 0, informativo): se sostiene.** Los dos revisores dan una precisión baja (23 % y 10 %) y coinciden en que los 15 casos fuera del subindicador depurado son legítimos.
- **A, subindicador depurado (peso 0,25): se sostiene solo como estimación central, no como cota prudente.** El segundo revisor ve 3 señales de 15 (20 %; peso 0,20, cota prudente 0) y, en una muestra propia de otros 20 casos depurados, 6 de 20 (30 %; peso 0,30, cota prudente 0,10). Con la regla de la cota prudente aplicada al segundo revisor o al consenso, el peso sería 0,10 como mucho.
- **B (peso 0,35): no se sostiene con dos revisores.** El desacuerdo es total, pero es una sola decisión de criterio repetida 30 veces, no 30 desacuerdos. Los dos revisores coinciden en los hechos: es una línea reglada sin selección discrecional del beneficiario. Discrepan en si la irregularidad formal basta para que sea señal. Hace falta fijar ese criterio antes de dar peso al indicador.

No se ha cambiado ningún peso ni código.

## Método

- **Casos:** los 30 de `data/raw/revisiones/revision_criterios_subjetivos.csv` y los 30 de `data/raw/revisiones/revision_linea_recurrente.csv`.
- **Datos:** una copia en solo lectura del almacén (`REV_DB`), con el contexto que imprimen los modos `contexto` de `analysis/revision_pesos/15_revision_criterios_subjetivos.py` y `13_revision_linea_recurrente.py`.
- **Clases:** `señal_plausible` y `legitimo_explicable`, con el criterio de `revision_menores.md`.
  - A: ¿el peso dominante del juicio de valor no se justifica por la naturaleza del contrato y es un riesgo de favorecer a un licitador?
  - B: ¿la repetición anual por concesión directa es una señal de irregularidad o tiene justificación legal o material?
- **Normativa consultada para B:** el Decreto 54/2024 del Consell (DOGV 22-05-2024) y la Resolución de 7 de mayo de 2025 de bases y convocatoria (DOGV 13-05-2025).
- **Estadísticos:** acuerdo bruto, kappa de Cohen, precisión de cada revisor, precisión de consenso (señal para ambos), intervalo de Wilson y peso con `peso_de` (10 % → 0, 90 % → 1) y su cota prudente (peso del límite inferior).
- **Resultado:** `data/raw/revisiones/segunda_revision_ciega.csv` (muestra, id, clase, subcausa, nota y fase).

### Incidencias del cegado

El cegado no fue perfecto en la muestra A. Hay que leer el kappa de A con esta reserva.

- **La muestra A regenerada no coincide con la original.** El universo del indicador ha cambiado desde la primera revisión (hoy son 1.552 alertas y 4 de los 30 casos originales ya no alertan), así que la misma semilla da otra muestra. Solo 7 casos coinciden.
- **Fase 1 (cegado completo):** se clasificaron y guardaron los 30 casos regenerados de A y los 30 de B antes de abrir ningún fichero de la primera revisión. B coincide en los 30 casos. De A sirven 7.
- **Fase 2 (cegado parcial):** al cruzar se vio el desajuste. En ese momento ya se había visto el reparto global de la primera revisión de A (7 señales y 23 legítimos), pero no la clase de ningún caso. De los 23 casos originales pendientes solo se leyó la columna `id`, y se clasificaron antes de volver a abrir el fichero.
- **El acuerdo difiere entre fases.** En los 7 casos de la fase 1 el acuerdo es de 4 de 7 (kappa 0). En los 23 de la fase 2 es de 22 de 23 (kappa 0,83). Puede ser azar, porque tres de los cuatro casos discutidos caen en la fase 1, o puede ser efecto de conocer la tasa base. No se puede distinguir con esta muestra.
- **Otros indicios menores:** al leer la lógica de muestreo de los scripts se vieron los nombres de las constantes de clase y el prefijo «Indicio moderado», sin ningún caso asociado.
- Los 23 casos regenerados que no están en la muestra original se conservan como `criterios_subjetivos_extra`. No tienen primera clasificación, pero dan una estimación independiente de la precisión.

## A. Criterios de juicio de valor mayoritarios

### Acuerdo

| | Rev. 2 legítimo | Rev. 2 señal |
|---|---:|---:|
| **Rev. 1 legítimo** | 23 | 0 |
| **Rev. 1 señal** | 4 | 3 |

- Acuerdo bruto 86,7 %; acuerdo esperado por azar 71,3 %; kappa 0,53 (moderado). El intervalo bootstrap va de 0,00 a 0,89: con 30 casos y pocas señales, el kappa es muy impreciso.
- El acuerdo en la clase legítima es alto (92 %) y en la clase señal es bajo (60 %).
- El desacuerdo va en un solo sentido: el segundo revisor nunca ve señal donde el primero no la ve.

### Precisión

| Conjunto | Revisor | Señales | Precisión | Wilson 95 % | Peso | Cota prudente |
|---|---|---:|---:|---|---:|---:|
| Muestra original (30) | 1 | 7 | 23,3 % | 11,8–40,9 % | 0,25 | 0,05 |
| Muestra original (30) | 2 | 3 | 10,0 % | 3,5–25,6 % | 0,05 | 0 |
| Muestra original (30) | consenso | 3 | 10,0 % | 3,5–25,6 % | 0,05 | 0 |
| Depurado original (15) | 1 | 7 | 46,7 % | 24,8–69,9 % | 0,45 | 0,25 |
| Depurado original (15) | 2 | 3 | 20,0 % | 7,0–45,2 % | 0,20 | 0 |
| Depurado original (15) | consenso | 3 | 20,0 % | 7,0–45,2 % | 0,20 | 0 |
| No depurado original (15) | 1 y 2 | 0 | 0 % | 0–20,4 % | 0 | 0 |
| Muestra regenerada (30) | 2 | 6 | 20,0 % | 9,5–37,3 % | 0,20 | 0 |
| Depurado regenerado (20) | 2 | 6 | 30,0 % | 14,5–51,9 % | 0,30 | 0,10 |
| Depurado, casos distintos del almacén actual (31) | 2 | 9 | 29,0 % | 16,1–46,6 % | 0,30 | 0,10 |

La precisión ponderada por estrato de la muestra original es 23,0 % para el primer revisor y 9,5 % para el segundo.

### Discrepancias

Las cuatro son señales «de indicio moderado» para el primer revisor y legítimas para el segundo. El segundo había anotado duda en tres de ellas.

| Contrato | Rev. 1 | Rev. 2 | Explicación |
|---|---|---|---|
| 19886186, ecógrafo basado en el acuerdo marco de INGESA | señal: segunda fase sin precio, distribuidor repetido | legítimo: contrato basado | El segundo revisor entiende que la concurrencia y el precio se fijan en el acuerdo marco. El primero valora que elegir equipo sin precio permite dirigir la marca. |
| 13378089, formación de 12.580 € con 80 % técnico | señal: el adjudicatario gana otros 15 contratos del órgano | legítimo: servicio intelectual, 4 ofertas | Se discute si la repetición del adjudicatario convierte en señal un peso que la naturaleza del servicio justifica. |
| 12550488, proyecto de ingeniería basado en acuerdo marco | señal: 100 % de juicio de valor con criterios sin nombre, adjudicatario repetido | legítimo: servicio intelectual, 4 ofertas | Misma cuestión. El dato solo dice «Criterio 1, 2 y 3», así que no se sabe si son de juicio de valor. |
| 20068202, servicios postales con 51 % | señal: criterios de arraigo que favorecen al operador con oficina local | legítimo: los criterios son automáticos, mal etiquetados | Los dos ven que no es juicio de valor. El primero cuenta el criterio restrictivo como señal; el segundo aplica el criterio estricto del indicador. |

Hay dos fuentes de desacuerdo:
- **La repetición del adjudicatario en el órgano.** El primer revisor la usa como agravante en tres casos y el segundo no. La validación posterior ya indica que no separa (43 % frente a 40 %), lo que apoya no usarla.
- **Los criterios automáticos mal etiquetados.** El segundo revisor los trata como artefacto del dato salvo que perfilen claramente al licitador.

Los tres casos de acuerdo en señal son los más claros: dos obras con proyecto definido y precio residual (13384928 y 16416248) y un acuerdo marco de reactivos químicos sin criterio de precio (9128763).

### ¿Se sostienen los pesos?

- **`criterios_subjetivos`, peso 0:** sí. La precisión es del 10–23 % según el revisor, y la cota prudente es 0–0,05.
- **`criterios_subjetivos_depurado`, peso 0,25:**
  - El filtro funciona: ningún revisor ve señales fuera de él (0 de 15 en la muestra original, 0 de 10 en la regenerada).
  - La precisión dentro del filtro depende del revisor: 47 % para el primero, 20–30 % para el segundo.
  - El peso 0,25 coincide con la estimación central del segundo revisor (0,20–0,30), pero no con su cota prudente (0–0,10). El peso actual se fijó como cota prudente del primer revisor.
  - Si se mantiene la regla de la cota prudente y se exige consenso, el peso sería 0,10. Si se acepta la estimación central, 0,25 es razonable.

## B. Línea directa recurrente

### Acuerdo

- El primer revisor clasifica los 30 casos como señal; el segundo, los 30 como legítimos. Acuerdo 0 %.
- El kappa es 0 por construcción, porque cada revisor usa una sola clase. No mide nada aquí.
- **La unidad real es la línea, no la alerta.** Las 30 alertas, igual que las 727 del universo, salen de dos decretos de una misma línea de LABORA para centros especiales de empleo. Es un desacuerdo, no treinta.

### En qué coinciden los revisores

- No hay selección discrecional del beneficiario: la ayuda la reciben todos los centros que cumplen los requisitos.
- Los centros de la muestra la siguen recibiendo en 2025 y 2026, ya en concurrencia.
- La primera revisión ya la describe como «irregularidad de procedimiento del concedente, no un indicio sobre el beneficiario».

### Por qué el segundo revisor la considera legítima

- **Hay cobertura legal estatal para el eje principal.** El preámbulo del Decreto 54/2024 dice que el Real Decreto 357/2006 «autoriza la concesión directa de las ayudas destinadas a los CEE», al amparo del artículo 22.2.c de la Ley General de Subvenciones, y las excluye de la concurrencia competitiva. La primera revisión no lo menciona.
- **El cambio a concurrencia en 2025 es de forma.**
  - El artículo 9 del Decreto 54/2024 concede «por fecha y hora de presentación de la solicitud».
  - La base decimoprimera de la Resolución de 7 de mayo de 2025 declara concurrencia competitiva, pero fija como criterio «el del momento de presentación de las correspondientes solicitudes».
  - La regla de reparto es la misma. No hay valoración comparativa ni antes ni después.
- **Los importes salen de una fórmula:** un porcentaje del salario mínimo por trabajador con discapacidad.
- **El eje complementario (10 casos) tiene una cobertura más débil.** Es la ayuda de hasta el 2 % de la ayuda salarial para el informe de auditor, un programa propio de la Generalitat que solo se apoya en el artículo 168.1.C de la Ley 1/2015. Aun así es accesoria, universal y por fórmula.

### Por qué el primer revisor la considera señal

- La Sindicatura (informe de LABORA de 2024) y la IGG piden convocar la línea en concurrencia.
- El propio órgano la convoca así desde 2025, luego la concurrencia era viable.
- No hay razones humanitarias, beneficiario único ni catástrofe.

El segundo revisor no ha comprobado el informe de la Sindicatura; lo toma de la primera revisión.

### ¿Se sostiene el peso 0,35?

No con la evidencia de dos revisores.

- La precisión es del 100 % para un revisor y del 0 % para el otro, sobre una sola línea. La precisión de consenso es 0.
- El desacuerdo no es de hechos, sino de qué mide el indicador:
  - si mide una **irregularidad formal del concedente** que el auditor ha señalado, la alerta es correcta, pero el peso no debería sumar al riesgo de los 727 beneficiarios, que no han sido elegidos;
  - si mide **riesgo de favorecer a un beneficiario**, que es lo que mide el resto de la puntuación, esta línea es un falso positivo.
- La primera revisión ya rebajó el peso de 1,0 a 0,35 por la falta de independencia y por la circularidad. La segunda añade dos datos: la autorización del Real Decreto 357/2006 y que la concurrencia de 2025 usa la misma regla.

**Propuesta:** decidir primero el criterio. Mientras no se decida, el indicador encaja mejor como informativo (peso 0) que con 0,35, porque la única línea que detecta es reglada y tiene cobertura estatal. Si aparecen otras líneas repetidas con selección de beneficiarios, habría que revisarlas por línea y con dos revisores.

## Limitaciones

- Son 30 casos por muestra y un solo par de revisores. El kappa de A tiene un intervalo de 0,00 a 0,89.
- El cegado de 23 casos de A fue parcial (se conocía la tasa base del primer revisor).
- En B la n efectiva es 1 (una línea) o 2 (dos decretos).
- El segundo revisor no ha abierto los pliegos: clasifica con los datos del almacén, como el primero. Varios casos de A dependen de si un criterio etiquetado como subjetivo lo es de verdad.

## Cómo reproducirlo

- Contexto: `REV_DB=<copia> uv run python analysis/revision_pesos/15_revision_criterios_subjetivos.py contexto` y lo mismo con `13_revision_linea_recurrente.py`. La muestra A que sale hoy no es la original; los casos originales están en el CSV de la primera revisión.
- Comparación: cruzar `segunda_revision_ciega.csv` con los dos CSV de la primera revisión por `id` y contar las clases.

## Doble revisión ciega de una muestra nueva (diciembre de 2026)

Se tomaron 30 alertas nuevas de `criterios_subjetivos_depurado` (semilla 2028), sin ninguna revisada antes (`data/raw/revisiones/muestra_ciega_criterios.csv`). Las clasificaron dos revisores por separado, con el mismo criterio escrito y sin acceso a revisiones previas:
- **revisor A:** `ciega_revisor_A.csv`;
- **revisor B**, otro modelo: `ciega_revisor_B.csv`. Vio de pasada, en un comentario del código, las tasas de revisiones anteriores.

| | Revisor A | Revisor B |
|---|---:|---:|
| Señal plausible | 6 | 6 |
| Legítimo explicable | 19 | 19 |
| Dato erróneo | 5 | 5 |

**Acuerdo:**
- 28 de 30 casos (93 %);
- **kappa 0,79** en señal frente a no señal y 0,81 con tres clases;
- consenso de 5 señales y 7 con al menos un revisor.

**Precisión:** 20 % (Wilson 10–37 %).

Los datos erróneos tienen causas sistemáticas y se corrigen en `_CRITERIOS_SUBJ_SQL`:
- «% de baja», que es precio, codificado como juicio de valor;
- experiencia, titulaciones y doctorados codificados como subjetivos, cuando se baremaban de forma automática;
- pesos que no suman 100.

Sin ellos, la precisión es de 6 de 25 (24 %): el peso por fórmula es 0,24 y la cota prudente, 0.

**Decisión: 0,15.** Esta es la evidencia más sólida, porque son dos revisores con buen acuerdo y una muestra nueva. Las revisiones anteriores, de un solo revisor, daban entre 41 y 47 %: probablemente sobrestimaban.

Los dos revisores coinciden en el tipo de señal: suministros u obras normalizados decididos por «memoria», «demo» o «mejoras», criterios de arraigo y combinación con oferta única.
