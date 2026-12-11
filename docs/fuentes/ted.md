# Contratación UE: TED (Tenders Electronic Daily)

Módulo: `ingest/ted.py` · Tests: `tests/test_ted.py` · Fixture: `tests/fixtures/ted/search.json`
Datos: `data/raw/ted/AAAAMM.jsonl.gz` (un fichero por mes de publicación, registros tal cual los
devuelve la API).

## Fuente

TED es la versión electrónica del Suplemento S del Diario Oficial de la UE (DOUE), editada por la
Oficina de Publicaciones. Recoge los anuncios de los contratos sujetos a regulación armonizada
(SARA, por encima de los umbrales de la Directiva 2014/24/UE): anuncios previos, licitaciones,
adjudicaciones, modificaciones, correcciones y anuncios de transparencia previa (VEAT).
Licencia: reutilización libre (Decisión 2011/833/UE).

Es una fuente **independiente de PLACSP** para el segmento de mayor valor. Sirve para comprobar
que lo publicado en PLACSP coincide con lo publicado en el DOUE y para detectar contratos SARA sin
anuncio en el DOUE.

## Acceso

API de búsqueda v3, pública y sin clave. Documentación: https://docs.ted.europa.eu/api/latest/index.html

```
POST https://api.ted.europa.eu/v3/notices/search
{"query": "...", "fields": [...], "limit": 181, "scope": "ALL",
 "paginationMode": "ITERATION", "iterationNextToken": "..."}
```

Consulta usada (un mes por petición, ambos extremos inclusive):

```
buyer-country=ESP
AND (place-of-performance IN (ES52 ES521 ES522 ES523)
     OR buyer-country-sub IN (ES52 ES521 ES522 ES523))
AND publication-date>=AAAAMMDD AND publication-date<=AAAAMMDD
```

Comportamiento observado (dic-2026):

- `fields` es obligatorio y debe cumplir `len(fields) × limit ≤ 10 000`. Si no, la API devuelve el
  error `SEARCH_FIELDS_PER_PAGE_EXCEEDS_MAX_LIMIT`. Con los 55 campos que pedimos, `limit` = 181.
- Si se pide un campo desconocido, la API responde 400 con la lista de los ~1 800 campos admitidos.
  Es la forma más rápida de descubrir nombres de campo.
- `scope` por defecto = `ALL`. `ACTIVE` devuelve solo los anuncios vigentes y `LATEST` solo los
  más recientes; no los usamos.
- El modo `PAGE` está limitado a 15 000 resultados. Usamos `ITERATION` y troceamos por mes; el mes
  con más anuncios tiene menos de 1 000.
- Si la respuesta trae `timedOut=true`, se reintenta. La descarga comprueba que el número de
  anuncios recibidos coincide con `totalNoticeCount`.
- `buyer-country-sub` (NUTS del comprador) solo existe en eForms. En los anuncios del esquema
  antiguo el filtro territorial depende únicamente del lugar de ejecución.

Descarga: `uv run python -m ingest.ted --desde 2019-01` (opcionalmente `--hasta AAAA-MM` y
`--forzar`). Las peticiones son secuenciales, con 0,5 s de pausa y reintentos exponenciales con
tenacity ante errores 5xx, 429 o de red. La escritura es atómica (`.part` → `.jsonl.gz`). Los meses
ya descargados se saltan, salvo los dos últimos, que se refrescan siempre. Descarga completa: unos
45 min y 43 MB.

Los enlaces XML y PDF de `ted.europa.eu` (`/notice/{n}/xml`) están protegidos por un WAF
(CloudFront devuelve 202 con un *challenge*). No se pueden descargar automáticamente, así que el
módulo solo usa la API de búsqueda.

## Volumen (descarga del 10-12-2026)

| Año | Anuncios | Esquema |
|---|---:|---|
| 2019 | 2 840 | antiguo |
| 2020 | 3 251 | antiguo |
| 2021 | 3 634 | antiguo |
| 2022 | 4 146 | antiguo |
| 2023 | 4 507 | 4 008 antiguo + 499 eForms |
| 2024 | 4 754 | 53 antiguo + 4 701 eForms |
| 2025 | 7 018 | eForms |
| 2026 (hasta 10-dic) | 7 272 | eForms |
| **Total** | **37 422** | 17 932 antiguo + 19 490 eForms |

El primer anuncio eForms es del 16-11-2023 y el último del esquema antiguo del 20-06-2024.

Por tipo de formulario (`form-type`): `result` 16 102, `competition` 15 153, `cont-modif` 2 827,
`planning` 1 797, `change` 1 359 y `dir-awa-pre` 184.

El salto de 2025 se debe sobre todo a eForms, que publica un anuncio de modificación
(`can-modif`) por cada modificación y asigna el NUTS del comprador. Además, el filtro por
`buyer-country-sub` añade compradores con sede en la CV que ejecutan fuera de ella.

**Ámbito:** 6 588 anuncios eForms (34 %) son de compradores **con sede fuera de la CV** (ADIF,
ministerios, mutuas, Renfe…) cuyo lugar de ejecución está en la CV. Para analizar los órganos de
la CV hay que filtrar por `comprador_nuts LIKE 'ES52%'` en eForms. En el esquema antiguo no hay
NUTS del comprador: se puede filtrar por NIF o por nombre. Entre los compradores también aparecen
organismos de la UE con sede en Alicante (EUIPO, Escuela Europea), que no tienen NIF español.

## Campos (`normalizar(registro) -> dict`)

Los textos multilingües se aplanan así: castellano, si no inglés, si no el primer idioma. Las
listas se deduplican y se unen con `" | "`. Las fechas se dejan en `AAAA-MM-DD`, sin zona horaria.
Los NIF se normalizan con `ingest.placsp.normaliza_nif`.

| Columna | Campo(s) API | Notas |
|---|---|---|
| `publicacion` | `publication-number` | p. ej. `324322-2024`; clave única |
| `esquema` | — | `eforms` si hay `notice-identifier`/`procedure-identifier`; si no, `antiguo` |
| `tipo_anuncio`, `tipo_formulario` | `notice-type`, `form-type` | `cn-standard`, `can-standard`, `can-modif`, `pin-*`, `corr`, `veat`… / `planning`, `competition`, `result`, `cont-modif`, `change`, `dir-awa-pre` |
| `fecha_publicacion`, `fecha_envio`, `doue_s` | `publication-date`, `dispatch-date`, `ojs-number` | |
| `id_anuncio`, `id_procedimiento` | `notice-identifier`, `procedure-identifier` | UUID eForms; `id_procedimiento` es común al CN, el CAN y las modificaciones |
| `anuncios_previos` | `RN` (antiguo), `modification-previous-notice-identifier`, `change-notice-version-identifier` | en el esquema antiguo, el CAN apunta a su CN (`RN`) |
| `expediente` | `internal-identifier-proc` (o el primero de `internal-identifier-lot`) | **nº de expediente nacional**, equivalente a `ContractFolderID` de PLACSP; solo eForms |
| `comprador_nombre`, `comprador_nif`, `comprador_ids` | `buyer-name`, `buyer-identifier` | `comprador_ids` conserva los ids brutos (a veces un id de plataforma de 14 dígitos además del NIF) |
| `comprador_nuts`, `comprador_ciudad`, `comprador_tipo`, `actividad` | `buyer-country-sub`, `buyer-city`, `buyer-legal-type`, `main-activity` | NUTS solo en eForms |
| `lugar_ejecucion` | `place-of-performance` | NUTS; puede incluir `ESP` u otras regiones |
| `titulo` | `title-proc`, si no `notice-title` | en el esquema antiguo solo existe `notice-title` = "España-Ciudad: descripción del CPV" (no es el título real) |
| `tipo_procedimiento`, `naturaleza` | `procedure-type`, `contract-nature-main-proc` / `NC` | `open`, `restricted`, `neg-wo-call`, `comp-dial`… |
| `cpv_principal`, `cpvs` | `main-classification-proc`, `classification-cpv` | |
| `acuerdo_marco`, `justificacion_directa`, `fecha_limite_ofertas` | `contract-framework-agreement`, `direct-award-justification-proc`, `deadline-receipt-tender-date-lot` | |
| `valor_total`, `moneda` | `total-value`, `total-value-cur` | en CN es el valor estimado; en CAN, el valor total adjudicado |
| `valor_estimado` | `estimated-value-proc`, o `total-value` si el anuncio no es de resultado | |
| `importe_adjudicado` | `result-value-notice` o `total-value` (solo `form-type=result`) | sin IVA |
| `importe_ofertas_ganadoras`, `oferta_mas_baja`, `oferta_mas_alta` | `tender-value`, `tender-value-lowest`, `tender-value-highest` | `tender-value` suele incluir el IVA (p. ej. 5 488 765,87 × 1,21 = 6 641 406,70): no usar como importe adjudicado |
| `n_lotes` | `identifier-lot` ∪ `result-lot-identifier` | |
| `adjudicatarios_nombre`, `adjudicatario_nif`, `adjudicatarios_nif`, `adjudicatarios_ids`, `n_adjudicatarios` | `winner-name`, `winner-identifier` | `adjudicatario_nif` es el primer NIF válido; los ids no españoles quedan en `adjudicatarios_ids` |
| `adjudicatario_pais`, `adjudicatario_tamano` | `winner-country`, `winner-size` | `sme`, `large`… |
| `ofertas_min`, `ofertas_max`, `lotes_un_licitador` | `BT-759-LotResult` + `BT-760-LotResult` | listas paralelas (cantidad, tipo): se toman las de tipo `tenders`, una por resultado de lote |
| `fecha_adjudicacion`, `fecha_formalizacion` | `winner-decision-date`, `contract-conclusion-date` | la más temprana |
| `url_html`, `url_pdf`, `url_xml` | `links` | |

## Cobertura (% no nulo)

| Campo | antiguo · result (7 778) | antiguo · competition (6 969) | eForms · result (8 324) | eForms · competition (8 184) |
|---|---:|---:|---:|---:|
| `comprador_nif` | 96,8 | 98,9 | 99,2 | 98,7 |
| `comprador_nuts` | 0 | 0 | 99,8 | 99,9 |
| `expediente` | 0 | 0 | 99,7 | 99,7 |
| `valor_estimado` | 0 | 99,4 | 2,6 | 98,7 |
| `importe_adjudicado` | 88,3 | — | 94,1 | — |
| `adjudicatario_nif` | **0** | — | 88,0 (93,5 con cualquier id) | — |
| `adjudicatarios_nombre` | **0** | — | 92,0 | — |
| `ofertas_min` (nº ofertas) | **0** | — | 98,1 | — |
| `fecha_adjudicacion` | 0 | — | 84,7 | — |
| `id_procedimiento` | 0 | 0 | 100 | 100 |
| `anuncios_previos` | 86,8 | 3,4 | 2,0 | 13,6 |

En eForms, 3 131 de 8 163 adjudicaciones con nº de ofertas tienen algún lote con una sola oferta.

## Limitaciones

- **Esquema antiguo (2019 → mediados de 2024):** la API de búsqueda no expone el adjudicatario, el
  nº de ofertas, el nº de expediente ni el título real. Esos datos están en el XML de cada anuncio
  (TED R2.0.9: `CONTRACTOR/NATIONALID`, `NB_TENDERS_RECEIVED`, `REFERENCE_NUMBER`), pero el XML de
  `ted.europa.eu` está detrás de un WAF. Alternativas que no se han probado: los paquetes
  mensuales de XML de TED y el conjunto *TED – Contract award notices* (CSV, 2006-2023) en
  data.europa.eu, que incluye el NIF del adjudicatario y el nº de ofertas.
- Los anuncios de corrección (`change`) y de modificación (`cont-modif`) son anuncios aparte: para
  tener el estado vigente hay que agrupar por `id_procedimiento` (eForms) o por `anuncios_previos`.
- Un mismo procedimiento produce varios anuncios (PIN, CN, CAN, modificaciones). No hay que sumar
  importes sin filtrar por `tipo_formulario`.
- `estimated-value-lot` repite a veces el valor total en cada lote: no sumarlo.
- `winner-identifier` puede incluir identificadores no españoles o internos (p. ej. `308751`). Solo
  se normalizan los que tienen forma de NIF/CIF/NIE.
- La cobertura territorial depende de que el poder adjudicador declare bien el NUTS. Los contratos
  con lugar de ejecución `ESP` (todo el país) y comprador fuera de la CV no se recogen.

## Cruce con PLACSP

**Clave recomendada (eForms, desde nov-2023): `(comprador_nif, expediente)` ↔
`(organo.nif, expediente)` de PLACSP**, normalizando el expediente (mayúsculas, sin espacios).
Prueba con los anuncios eForms de compradores con NUTS ES52* publicados desde mayo de 2026,
contra los expedientes de PLACSP-CV de abr–dic 2026:

- licitaciones (`competition`): 1 258 de 1 294 cruzan (97,2 %);
- adjudicaciones (`result`): 1 118 de 1 131 cruzan (98,9 %); el NIF del adjudicatario coincide en
  984 de 987 casos comparables.

Los que no cruzan son sobre todo organismos sin NIF español (EUIPO, Escuela Europea), órganos sin
`buyer-identifier` o expedientes con formato distinto. El expediente solo (sin NIF) cruza casi lo
mismo, pero con riesgo de colisiones entre órganos (expedientes tipo `2025-0008`). Como varios
órganos de la GVA comparten el NIF `S4611001A`, si se usa el NIF de la Generalitat hay que
confirmar la coincidencia por importe o CPV.

**Esquema antiguo (2019 → 2024):** no hay expediente ni adjudicatario. Cruce aproximado por
`comprador_nif` + `cpv_principal` (a 2-3 dígitos) + importe (`valor_total` frente al valor estimado
o el importe adjudicado de PLACSP, con tolerancia de ±1 %) + fecha (publicación DOUE frente a
`avisos[medio='DOUE'].fechas` de PLACSP, ±7 días). PLACSP registra la fecha de publicación en el
DOUE pero no el nº de anuncio TED. El `RN` del CAN antiguo enlaza con su CN.

**Indicadores posibles:**

- contratos SARA en PLACSP (`sujeto_regulacion_armonizada = true`) sin anuncio TED;
- discrepancias de importe o adjudicatario entre TED y PLACSP;
- adjudicaciones SARA con un único licitador (`lotes_un_licitador > 0`);
- plazos de presentación (`fecha_limite_ofertas - fecha_envio`) inferiores a los mínimos de la
  Directiva.

## Importes: limpieza antes de sumar

El importe de los anuncios de adjudicación no se puede sumar tal cual: sin limpiar, 2025 sumaría 25.338 M€ y 2026 74.009 M€ para compradores de la CV. `warehouse/build.py` añade a la tabla `ted` tres columnas:

- `marco`: acuerdo marco, por la marca de eForms o por el título («acuerdo marco», «acord marc», «framework agreement»). Su importe es el techo del acuerdo, no un gasto. Los acuerdos nacionales de TRAGSA, INGESA o la central de compras del Estado llegan a 47.000 M€ y aparecen porque declaran la CV como lugar de ejecución.
- `duplicado`: republicación de un procedimiento eForms con el mismo importe; se conserva la más reciente.
- `importe_limpio`: el importe adjudicado, salvo que el anuncio sea un acuerdo marco, un duplicado o un importe incoherente. Incoherente significa más de 10 veces el valor estimado, o más de 10 veces la suma de las ofertas ganadoras (p. ej. 58.723 M€ frente a 113 M€ en un suministro de medicamentos de Sanidad, en 2026).

Con la limpieza, el importe de los compradores de la CV queda entre 1.600 y 5.900 M€ al año. Un 7–15 % de los anuncios con importe queda fuera de la suma.
