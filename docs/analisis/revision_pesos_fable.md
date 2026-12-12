# Revisión independiente de los pesos y los modelos (12-12-2026)

Una segunda revisión, hecha con otro modelo de IA (Claude Fable), comprobó la fórmula de pesos, las formas de combinar las alertas y la validación con la Sindicatura. Sus scripts están en `analysis/revision_pesos/` y solo leen el almacén. Se ejecutan desde esa carpeta con `uv run python <script>`.

## Conclusión

- El recálculo desde `data/raw/revisiones/reevaluacion_*.csv` reproduce los pesos documentados.
- Ninguna fórmula ni modelo mejora de forma robusta el AUC frente a la Sindicatura.
- Había cuatro errores concretos y una tabla publicada que era un artefacto de cálculo.

## Problemas encontrados

1. **La tabla «los modelos ajustados predicen peor» (0,47 frente a 0,54) era un artefacto.**
   - `analysis/modelo_contratos.py` juntaba las predicciones de particiones con interceptos distintos en un único AUC. Con informes cuya tasa de incidencia va del 0 % al 100 %, eso sesga el AUC a la baja.
   - Prueba: un modelo de un parámetro con el mismo orden que la puntuación daba 0,452 con ese protocolo.
   - Calculando el AUC dentro de cada partición, los modelos empatan con la puntuación: diferencias de −0,03 a +0,05.
2. **Los IC ignoraban la agrupación por informe.** Remuestreando informes, el AUC global es 0,54 (0,48–0,61): no se distingue de 0,5.
3. **`oferta_sin_baja` = 0,2** se había ajustado sobre la muestra de validación. Su ganancia de AUC es ruido con bootstrap por informe (−0,020 a +0,004). Además, sus subindicadores se calcularon como incremento sobre un padre de 0, así que sumaban 0,9 en vez de 0,7 (71 contratos).
4. **`menor_cerca_umbral` pesaba 0,55 con y sin compañía, pero la precisión es opuesta.**
   - Aislado (matiz C4): 1 de 15 (8 %, Wilson 2–34 %).
   - Acompañado: 14 de 15 (96 %). Fisher p = 3·10⁻⁶.
   - Cautela: 14 de los 15 aislados se clasificaron por la regla por defecto de la revisión, así que es el criterio del propio proyecto, no una observación independiente.
5. **La familia de menores no es aditiva.** Cerca del umbral + fraccionamiento sumaba 1,15, más que la oferta única, con una precisión conjunta del 83 % (20 de 24), que por fórmula son 0,82.
6. **El suplemento de +0,10 por coincidir con la Sindicatura se apoyaba en cifras caducadas.**
   - Emergencia: la tabla actual da 0 de 6 coincidencias (p = 1).
   - `plazo_corto`: p = 0,077.
   - `plazo_corto_un_dia`: 7 de 7 entre 17 pruebas sin corrección por comparaciones múltiples.
   - `validacion_sindicatura.md` (AUC 0,46, OR 21) también está desfasado.
7. **Las precisiones documentadas no son las del universo actual.** En 87 de los 564 casos de la muestra la alerta ya no existe. Con los casos vigentes, `adjudicacion_sobre_presupuesto` tendría un 51 % y `fraccionamiento_vinculadas` un 39 %. No se recalculan sin una muestra nueva, porque las reglas salieron de la misma muestra.
8. **Problemas menores.**
   - Las escalas de contratos (10 %→0, 90 %→1) y subvenciones (5 %→0, 75 %→1) no son comparables: un 25 % vale 0,25 en contratos y 0,5 en subvenciones.
   - El IC bootstrap de cada peso es de ±0,2, así que diferencias de 0,05 no significan nada.
   - En `validacion_contratos.py` se toma la puntuación máxima entre lotes pero la unión de sus alertas; difieren en 20 contratos.

## Cambios aplicados

| Cambio | Detalle |
|---|---|
| P1 Familia de menores | `menor_cerca_umbral` 0,55 → 0,1 (luego 0,4: ver la segunda ronda). Nuevo subindicador `menor_cerca_umbral_acompanado` (+0,65, total 0,75). `fraccionamiento` 0,6 → 0,55. Tope de 0,85 en la suma de la familia (`FAMILIA_MENORES`, `TOPE_FAMILIA_MENORES`). |
| P2 Oferta sin baja | 0,2 → 0 (informativo). Los subindicadores quedan en 0,7. |
| P3 Suplemento de la Sindicatura | Se quita. `emergencia` 0,2 → 0,1 (sus subindicadores suben 0,1 y mantienen el total), `plazo_corto` 0,8 → 0,7, `plazo_corto_un_dia` 0,5 → 0,4. |
| P4 Validación | `modelo_contratos.py`: AUC dentro de cada partición e IC por bootstrap de informes. Metodología reescrita: «no mejoran», no «empeoran». |
| P5 Etiqueta objetivo | AUC frente a las incidencias que los indicadores pretenden detectar (fraccionamiento, procedimiento inadecuado, emergencia injustificada, concurrencia), fijadas de antemano: **0,645 (0,54–0,72)**, frente a 0,539 (0,48–0,61) para cualquier incidencia. |

**Efecto.**
- Los contratos con puntuación de 1 o más bajan de unos 26.000 a 18.852.
- El AUC frente a cualquier incidencia no cambia (0,540 → 0,539).
- En validación cruzada, las logísticas quedan a +0,018 de la puntuación: L2 con percentiles −0,006 a 0,048 y la de coeficientes ≥ 0 con 0,006 a 0,032. Es una diferencia demasiado pequeña para cambiar unos pesos explicables.

## Probado y descartado

| Alternativa | Diferencia de AUC frente a la suma |
|---|---|
| Noisy-OR (1 − ∏(1 − p)) con la precisión | −0,003 (−0,018 a 0,010) |
| Máximo por familia + suma | −0,003 (−0,019 a 0,010) |
| Peso máximo | 0,000 (−0,007 a 0,007) |
| Número de alertas | −0,002 (−0,015 a 0,009) |

Tampoco se aplican:
- pesos ajustados a la Sindicatura, ni con signo ni con un prior en los pesos actuales;
- ponderación por importe, porque no hay evidencia para calibrarla;
- recalcular pesos con las precisiones tras las reglas sin una muestra nueva.

## Segunda ronda (12-12-2026)

- **Escalas.** Las subvenciones usan ya la escala de los contratos (10 % → 0, 90 % → 1). Cada peso se convirtió conservando la precisión implícita:

  | Indicador | Antes | Ahora |
  |---|---:|---:|
  | Directa no nominativa | 0,5 | 0,3 |
  | Recurrente | 0,4 | 0,2 |
  | Contratista | 0,8 | 0,55 |
  | Entidad nueva | 0,3 | 0,1 |
  | Línea directa repetida (sin medir; provisional) | 0,2 | 0,1 |

  La tardía y el contratista de otro organismo siguen con +0,1 sobre la directa, así que su total baja de 0,6 a 0,4. La empresa nueva se queda en 0,5.
- **Lotes.** `validacion_contratos.py` toma la puntuación y las alertas del mismo lote, el de mayor puntuación. Con ello cambian varias coincidencias:
  - `plazo_corto_un_dia` pasa de 7 contratos a 1 y `oferta_sin_baja` de 17 a 9: los inflaba la unión de lotes;
  - el menor cerca del umbral frente a fraccionamiento queda en OR 16 (p < 0,001): acompañados 6 de 18, aislados 1 de 11, resto 6 de 311;
  - el AUC global no cambia (0,539).
- **Validación cruzada.** Con los lotes corregidos, la logística con L2 queda en +0,038 sobre la puntuación (percentiles entre repeticiones de 0,014 a 0,070). No se adopta, por las razones de `validacion_sindicatura.md`.
- **`validacion_sindicatura.md`** está actualizado.
- **Revisión manual de 30 menores aislados nuevos** (`data/raw/revisiones/revision_c4_aislados.csv`, script `12_revision_c4_aislados.py`). Muestra aleatoria con semilla 2026: 15 del periodo base y 15 del de estudio, por ámbito.
  - **Resultado:** 13 señales (9 claras y 4 moderadas) y 17 legítimos. Precisión 43 % (Wilson 27–61 %), 37 % ponderando las moderadas a la mitad. La regla por defecto que daba 1 de 15 estaba sesgada.
  - **Señales claras:**
    - Llaurí: tres menores de 14.800–14.900 € para la misma documentación urbanística, repetido en 2026.
    - Carcaixent: obras de viales repartidas entre cuatro empresas.
    - Junta Central Fallera: sonorización por menor todos los años a la misma empresa.
    - Monóvar: caminos a 39.99x € cada año.
    - Castellón: cinco asistencias técnicas en 4 meses.
    - Chiva: asesoría jurídica entre despachos y órganos.
    - Gandía: Plan Corresponsables en tres menores.
  - **Dónde falla C4:**
    - ventana de ±12 meses;
    - similitud léxica, sobre todo entre castellano y valenciano;
    - órganos hermanos de la misma administración;
    - tipos de contrato distintos;
    - menores «puente» de un contrato licitado vencido.
  - **Ampliar C4 no sirve.** Se probó extenderla a la administración y a 24 meses: pasa 9 de los 30 a «acompañados», con 4 señales, que es la misma precisión que los que quedan. Se descarta.
  - **Pesos:** el aislado pasa a 0,4 (fórmula con el 37 %) y el acompañado sigue en 0,75 en total (+0,35). Con los pesos nuevos hay 18.884 contratos con puntuación de 1 o más. El AUC frente a la Sindicatura no cambia: 0,538 frente a cualquier incidencia y 0,645 frente a la incidencia objetivo.

## Pendiente

- Los cinco fallos de C4 son semánticos: un clasificador de objetos que entienda castellano y valenciano podría separar mejor los aislados. Hasta entonces, la diferencia de peso se basa en la muestra manual.
