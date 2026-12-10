# Legislación: API de datos abiertos del BOE (legislación consolidada)

Módulo: `legal/boe.py` · Corpus: `config/normas.yaml` · Tests: `tests/test_legal.py` ·
Fixtures: `tests/fixtures/legal/`

## Acceso

Base: `https://www.boe.es/datosabiertos/api/legislacion-consolidada`

| Endpoint | Formato | Nota |
|---|---|---|
| `/id/{id}/metadatos` | JSON o XML | Exige cabecera `Accept: application/json` o `application/xml`; sin ella → 400 |
| `/id/{id}/texto` | **sólo XML** | Con `Accept: application/json` → 400 "No soportado ningún mime type" |
| `/id/{id}/texto/indice` | XML/JSON | Índice de bloques con fecha de actualización |
| `/id/{id}/texto/bloque/{id_bloque}` | XML | Un bloque concreto |
| `?query=...&limit=N` | JSON/XML | Búsqueda; p. ej. `{"query":{"query_string":{"query":"titulo:\"Sector Público Instrumental\" and departamento@codigo:8162"}},"sort":[{"fecha_publicacion":"desc"}]}` (8162 = Comunitat Valenciana) |

Normas **no consolidadas** (p. ej. leyes valencianas de acompañamiento): texto original
del diario en `https://www.boe.es/diario_boe/xml.php?id={id}` (sin cabecera).

### Estructura de `/texto`

```xml
<bloque id="a1-30" tipo="precepto" titulo="Artículo 118">
  <version id_norma="BOE-A-2017-12902" fecha_publicacion="20171109" fecha_vigencia="20180309">
    <p class="articulo">Artículo 118. Expediente de contratación en contratos menores.</p>
    <p class="parrafo">1. ...</p>
  </version>
  <version id_norma="BOE-A-2020-1651" fecha_publicacion="20200205" fecha_vigencia="20200206">
    ...
    <blockquote><p class="nota_pie">Se modifica ... Ref. BOE-A-2020-1651</p></blockquote>
  </version>
</bloque>
```

Tipos de bloque: `precepto` (artículos, disposiciones, anexos), `encabezado`
(LIBRO/TÍTULO/CAPÍTULO/Sección), `preambulo`, `nota_inicial`, `firma`. Cada bloque
conserva **todas sus redacciones**: la vigente es la última `version` con
`fecha_vigencia` ≤ fecha de referencia (permite reconstruir la norma vigente en cualquier
fecha del periodo 2019–hoy, útil para juzgar un expediente con la ley de su momento).

## Salida (`articulos(id)`, `parse_consolidado`, `parse_diario`)

Una fila por precepto:

| Campo | Descripción |
|---|---|
| `id_norma`, `titulo_norma` | identificador BOE y título oficial |
| `fecha_actualizacion` | última actualización de la consolidación (metadatos) |
| `articulo` | "Artículo 118", "Disposición adicional tercera"... |
| `rubrica` | encabezado completo ("Artículo 118. Expediente de contratación en contratos menores.") |
| `texto` | texto vigente (párrafos separados por `\n`; tablas aplanadas por filas) |
| `bloque_id`, `ruta` | id del bloque y ruta jerárquica ("LIBRO SEGUNDO ... > TÍTULO I ... > CAPÍTULO I ...") |
| `fecha_vigencia_redaccion`, `norma_redaccion` | desde cuándo y por qué norma rige esa redacción |
| `notas` | notas de modificación (blockquote), separadas del texto |
| `fuente` | `consolidada` o `diario` |

Volcado: `data/raw/legal/{id}.jsonl`. Ejemplo: LCSP (BOE-A-2017-12902) → 430 preceptos.

### Normas no consolidadas (`parse_diario`)

El texto original de las leyes de acompañamiento contiene artículos de *otras* leyes entre
comillas («Artículo 1.4-3 ...»). Heurística: se ignoran párrafos que empiezan por «; los
artículos propios deben ser correlativos (1, 2, 3...); las disposiciones deben seguir el
orden adicional → transitoria → derogatoria → final empezando por "primera"/"única";
anexos sólo tras las finales. Validado en las 8 normas no consolidadas del corpus
(p. ej. Ley 5/2025: 347 artículos + 15 disposiciones, sin huecos). Estas normas se dan
**tal como se publicaron** (sin modificaciones posteriores).

## Corpus (`config/normas.yaml`) — 25 normas, todas verificadas contra la API

Estatales (consolidadas): Ley 9/2017 LCSP `BOE-A-2017-12902`; Ley 38/2003 LGS
`BOE-A-2003-20977`; RD 887/2006 `BOE-A-2006-13371`; Ley 19/2013 `BOE-A-2013-12887`;
Ley 7/1985 LRBRL `BOE-A-1985-5392`; RDL 2/2004 TRLRHL `BOE-A-2004-4214`; LO 2/2012
`BOE-A-2012-5730`; Ley 2/2023 `BOE-A-2023-4513`; LO 10/1995 Código Penal `BOE-A-1995-25444`.

Valencianas (consolidadas): Ley 1/2022 Transparencia `BOE-A-2022-8187`; Ley 11/2016
Antifrau `BOE-A-2016-12048`; Ley 22/2018 Inspección General de Servicios
`BOE-A-2018-16342`; Ley 1/2015 Hacienda/SPI/Subvenciones `BOE-A-2015-1952`; Ley 8/2010
régimen local `BOE-A-2010-11729`; Ley 6/2024 simplificación administrativa `BOE-A-2025-1`;
Ley 3/2026 hiperregulación `BOE-A-2026-15683`; Ley 3/2020 acompañamiento 2021
`BOE-A-2021-1859`.

Valencianas (sólo diario, no consolidadas): Ley 3/2024 (modifica Ley 11/2016 Antifrau)
`BOE-A-2024-16513`; Ley 4/2024 (modifica Ley 1/2022 Transparencia) `BOE-A-2024-20162`;
leyes de acompañamiento Ley 9/2019 `BOE-A-2020-1010`, Ley 7/2021 `BOE-A-2022-1018`,
Ley 8/2022 `BOE-A-2023-5482`, Ley 7/2023 `BOE-A-2024-2666`, Ley 5/2025
`BOE-A-2025-11959` (corrección `BOE-A-2025-12535`), Ley 5/2026 `BOE-A-2026-19331`.

No encontrados: **decretos-ley del Consell de simplificación administrativa 2023–2026**.
Los decretos-ley valencianos sólo se publican en el DOGV (no en el BOE); la colección
consolidada incluye algunos con id `DOGV-r-AAAA-9XXXX`, pero la búsqueda
(departamento 8162, rango Decreto-ley) sólo devuelve el DL 20/2024 (urbanismo DANA).
Para ellos habría que usar el DOGV.

## Licencia

Reutilización libre de los datos del BOE citando la fuente, sin alterar el contenido ni
sugerir respaldo oficial: <https://www.boe.es/informacion/aviso_legal/>. Los textos
consolidados **no tienen valor jurídico** (sólo el publicado en el diario oficial).

## Limitaciones

- `/texto` sólo en XML; los metadatos de error vienen en XML aunque se pida JSON.
- La consolidación de leyes autonómicas tiene cobertura parcial y puede ir con retraso
  respecto al DOGV; la versión valenciana oficial es la del DOGV.
- En normas no consolidadas, la `ruta` de las disposiciones arrastra el último TÍTULO
  (el diario no marca el inicio de la parte final).

## Uso

```bash
uv run python -m legal.boe BOE-A-2017-12902   # una norma
uv run python -m legal.boe --todas            # todo config/normas.yaml -> data/raw/legal/
```
