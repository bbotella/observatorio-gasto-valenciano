# Cruces entre fuentes de contratación: PLACSP, TED y REGCON

- **Código:** `analysis/cruces_contratos.py` (se ejecuta dentro de `analysis.run`).
- **Tablas:** `placsp_sara_ted`, `placsp_sara_ted_resumen`, `regcon_placsp`, `regcon_placsp_resumen`.
- **Fecha:** diciembre de 2026.

## 1. Contratos armonizados (SARA) en PLACSP sin anuncio en el DOUE

Los contratos sujetos a regulación armonizada deben anunciarse en el Diario Oficial de la UE (LCSP art. 135). Se buscan en TED las licitaciones de PLACSP marcadas como SARA y publicadas desde 2024. Desde el 25-10-2023 los anuncios TED usan eForms, que traen el número de expediente.

**Excluidos**, porque no llevan anuncio propio o la marca SARA es incoherente:
- contratos basados en acuerdos marco o sistemas dinámicos (se anunció el acuerdo marco), detectados por procedimiento, objeto o expediente;
- prórrogas, negociados sin publicidad y contratos en estado «Anuncio previo»;
- procedimientos abiertos simplificados y valores estimados menores de 140.000 €;
- expedientes de 2022 o anteriores: se licitaron con el esquema antiguo de TED, que no trae expediente;
- órganos estatales situados en la Comunitat (el filtro territorial de TED no los recoge bien).

**Emparejamiento**, en este orden:
1. NIF del órgano y expediente normalizado (mayúsculas, sin separadores);
2. solo el expediente, si tiene al menos 8 caracteres y es único en TED;
3. expediente y CPV a 5 dígitos: entidades de la GVA que publican en TED con el NIF de la Generalitat;
4. anuncios del esquema antiguo publicados aún en 2024: misma división CPV, publicación a ±10 días y valor a ±5 %.

**Resultado:** 4.804 contratos SARA; 300 (6 %) sin anuncio encontrado.

| Año | Contratos SARA | Sin anuncio | % | Valor estimado sin anuncio |
|---|---|---|---|---|
| 2024 | 1.573 | 110 | 7,0 % | 140,9 M€ |
| 2025 | 1.620 | 95 | 5,9 % | 77,3 M€ |
| 2026 | 1.611 | 95 | 5,9 % | 83,3 M€ |

Por administración: Generalitat y su sector público 8,2 % (203 de 2.484), ayuntamientos 4,4 %, Diputación de Valencia 7,5 %, Castellón 2,1 % y Alicante 0,6 %.

**Cautela.** «Sin anuncio» significa «no encontrado en la descarga de TED de la Comunitat». Esa descarga filtra por NUTS: un anuncio con el NUTS mal declarado (p. ej. solo `ESP`) no está, y algunos expedientes se escriben de forma distinta en cada fuente. Se comprobaron a mano en la API de TED 5 de los casos más grandes y ninguno apareció. Aun así, antes de afirmar un incumplimiento hay que buscar cada caso en ted.europa.eu.

## 2. Contratos del REGCON que no aparecen en PLACSP

El Registro Oficial de Contratos de la Generalitat (REGCON, vía GVA Oberta) se compara con PLACSP, donde está el perfil de contratante de la Generalitat (publicación obligatoria, LCSP art. 63). Se usan los contratos no menores ni basados en acuerdos marco. La clave es el expediente normalizado, quitando sufijos de lote (`/L04`, `LOTE 1…`) y anotaciones entre paréntesis. También cuentan como presentes los contratos con `url_placsp`.

| Año | Contratos | Sin PLACSP | % | Importe adjudicado sin PLACSP |
|---|---|---|---|---|
| 2019 | 2.220 | 343 | 15,5 % | 39,7 M€ |
| 2020 | 1.930 | 315 | 16,3 % | 79,2 M€ |
| 2021 | 2.357 | 214 | 9,1 % | 32,2 M€ |
| 2022 | 2.661 | 147 | 5,5 % | 34,8 M€ |
| 2023 | 2.440 | 128 | 5,2 % | 63,7 M€ |
| 2024 | 1.324 | 70 | 5,3 % | 10,7 M€ |
| 2025 | 1.838 | 54 | 2,9 % | 34,9 M€ |
| 2026 | 1.178 | 40 | 3,4 % | 11,2 M€ |

- La tasa baja con los años. En 2019–2020 parte de los órganos aún publicaban en perfiles propios.
- También se marcan los contratos que sí están en PLACSP pero con un adjudicatario cuyo NIF no coincide (`mismo_adjudicatario = false`): de 55 a 165 al año. Muchos serán UTE o cambios de NIF, pero conviene revisarlos.

## Uso
Son listas de comprobación para periodistas e investigadores, no conclusiones. El portal muestra los contratos SARA sin anuncio y los contratos del REGCON sin PLACSP, con enlace a la fuente.
