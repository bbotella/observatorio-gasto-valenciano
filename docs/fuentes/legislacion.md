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

## DOGV (Diari Oficial de la Generalitat Valenciana)

Módulo: `legal/dogv.py` · Corpus: sección `dogv:` de `config/normas.yaml` · Tests:
`tests/test_dogv.py` · Fixtures: `tests/fixtures/legal/dogv/`

Los decretos-ley del Consell, los decretos y las resoluciones (p. ej. de la Intervención
General) sólo se publican en el DOGV; el BOE sólo recoge las leyes. Para ellos se usa el
propio DOGV.

### Acceso (verificado 2026-12-10)

`https://dogv.gva.es` es una SPA Angular embebida en Liferay; no hay datos abiertos ni API
documentada, pero el frontal (`/dogv-portal-frontend/main.*.js`) consume una **API REST
JSON pública, sin autenticación**, en `https://dogv.gva.es/dogv-portal`. Todos los GET
aceptan `lang=es_es` (castellano) o `lang=va_va` (valenciano).

| Endpoint | Devuelve |
|---|---|
| `GET /disposicion/{id}` | metadatos + `texto` en HTML (o texto plano en algunas normas antiguas sin consolidar). Si `consolidacion: true`, el texto es la **versión consolidada vigente** ("Versión vigente: dd.mm.aaaa") con notas de modificación en tablas |
| `GET /disposicion/{id}/fechasVigencia` | versiones consolidadas `[{id, fechaInicioVigencia, fechaFinVigencia, inicial}]` |
| `GET /disposicion/{id}/textoVigencia?idConsolidacion=N` | `{"texto": html}` de esa versión (permite la redacción vigente en una fecha) |
| `GET /disposicion/{id}/analisisJuridico` | normas que modifica/deroga y por las que es modificada, derogada o convalidada |
| `GET /disposicion/{id}/permalink` | ruta ELI, p. ej. `es-vc/dl/2024/11/12/11/dof/spa/html` |
| `GET /disposicion/id?date=2024-11-12&type=dl&number=11&jurisdiction=es-vc` | ELI → `id` |
| `GET /dogv/obtenerIdDogv/2024-11884` | signatura → `id` (con `/` en vez de `-` → 403) |
| `POST /dogv/search?page=0&size=50&sort=` | búsqueda; cuerpo JSON `BusquedaDTO`: `texto`, `soloTitulo`, `tiposDocumentosId`, `fechaInicioPublicacion`/`fechaFinPublicacion` (**`dd-mm-aaaa`**; otro formato → 400), `fechaInicioDocumento`/`fechaFinDocumento`, `numeroDocumento`, `organismosEmisoresId`... Respuesta paginada `{totalPages, totalElements, content:[...]}` |
| `GET /busquedaAvanzada/tiposDocumentos` | ids de tipo: Decreto 13, Decreto legislativo 14, **Decreto ley 15**, Ley 23, Orden 29, Resolución 36, Instrucción 21, Acuerdo 1... |
| `GET /dogv/latest` | sumario del último DOGV |
| `GET /export/disposicion/xml/{id}` | metadatos ELI en JSON (títulos es/va, tipo, fechas); no incluye el texto |

Identificadores: el `id` interno (p. ej. 405922) sólo sirve para la API. El identificador
público y estable es la **signatura** o código de inserción `AAAA/NNNNN` (`2024/11884`),
que da la URL oficial `https://dogv.gva.es/es/resultat-dogv?signatura=2024/11884` y el
nombre del PDF. También hay URL ELI `https://dogv.gva.es/es/eli/es-vc/{l|dl|d}/AAAA/MM/DD/{número}/dof/spa/html`
(las resoluciones no tienen ELI). En el corpus se usa `DOGV-AAAA-NNNNN`.

`robots.txt` **prohíbe `/datos/`** (los PDF), además de una lista de disposiciones
desindexadas por protección de datos; por eso se usa siempre el HTML de la API, nunca el PDF.

### Uso

```bash
uv run python -m legal.dogv DOGV-2024-11884       # signatura, 2024/11884, URL resultat-dogv o ELI
uv run python -m legal.dogv --todas               # sección dogv: de config/normas.yaml
uv run python -m legal.dogv --buscar 2023-01-01 2026-12-31 decreto-ley [texto]   # JSON por línea
```

Desde Python: `dogv.articulos(ident, fecha_referencia=None)`,
`dogv.buscar(desde, hasta, tipos=("decreto-ley",), texto="")`, `dogv.resolver(ident)`.

### Troceado (`parse_html`)

Mismo esquema de salida que `legal/boe.py` (`id_norma`, `titulo_norma`,
`fecha_actualizacion`, `articulo`, `rubrica`, `texto`, `bloque_id`, `ruta`,
`fecha_vigencia_redaccion`, `norma_redaccion`, `notas`, `fuente`) en
`data/raw/legal/DOGV-AAAA-NNNNN.jsonl`. `fuente` es `consolidada` (con
`fecha_vigencia_redaccion` = inicio de la versión) o `diario` (texto publicado).
Reutiliza de `legal.boe` los ordinales y el patrón de disposiciones. Reglas:

- El DOGV marca las rúbricas propias en cursiva (`<i>Artículo 5. ...</i>`, a veces partida
  en varios `<i>` o dentro de `<a name>`); el texto citado de normas modificadas empieza por
  comillas y se ignora como rúbrica.
- Se salta el ÍNDICE (rúbricas seguidas sin texto) y el preámbulo.
- Artículos correlativos (o "único"); disposiciones en orden adicional → transitoria →
  derogatoria → final, con nombre completo o abreviado bajo el encabezado de grupo
  ("DISPOSICIONES ADICIONALES" + "<i>Segunda. Contratación de emergencia</i>" →
  `Disposición adicional segunda`).
- Resoluciones: apartados "Primero./Segundo." → `Apartado primero`...
- Se corta en la firma ("València, 12 de noviembre de 2024"); los ANEXOS tras la firma o las
  disposiciones finales son preceptos propios (con sus artículos como `an-aN`).
- Tablas de notas de la versión consolidada ("se deroga por...") → `notas`; tablas de
  contenido → filas `a | b | c`.

### Corpus DOGV (`dogv:` en `config/normas.yaml`) — 19 disposiciones, todas descargadas

Cada entrada lleva `id`, `titulo`, `fecha`, `publicacion`, `estado`, `consolidada`,
`materia` (contratacion/subvenciones/control/transparencia/dana/simplificacion), `cambio`
(qué cambia respecto al régimen general) y `url` oficial (+ `eli`).

- DANA 2024: DL 11/2024 `DOGV-2024-11884` (emergencia art. 120 LCSP para todo lo DANA,
  concesión directa plurianual, control financiero en lugar de función interventora,
  exención de estar al corriente, modificaciones presupuestarias sin límites); Decretos
  163/2024 `DOGV-2024-11558` y 164/2024 `DOGV-2024-11559` (concesión directa, justificación
  mínima, control del 5 %, exención de fiscalización previa); DL 16/2024 `DOGV-2024-13532` y
  DL 5/2025 `DOGV-2025-5701` (créditos extraordinarios de 700 M€ y 2.364 M€); DL 19/2024
  `DOGV-2024-13785`; DL 3/2025 `DOGV-2025-938` (derogado); DL 8/2026 `DOGV-2026-34062`
  (condonación de reintegros); DL 10/2026 `DOGV-2026-37681` (dana "Adam" 2026); DL 1/2024
  `DOGV-2024-815` (DANA 2019 Vega Baja).
- Simplificación: DL 7/2024 `DOGV-2024-6750` y DL 14/2025 `DOGV-2025-52316` (ambos
  derogados por la Ley 3/2026, pero rigieron 2024-2026 y modificaron la Ley 1/2015 en
  subvenciones y control), Decreto 54/2025 `DOGV-2025-11622`.
- Contratación: Decreto 97/2024 `DOGV-2024-8053` (Junta Superior de Contratación), DL
  12/2025 `DOGV-2025-28794` (delegación de obras sanitarias a ayuntamientos).
- Control interno: Decreto 31/2024 `DOGV-2024-2257` (comprobación material de la inversión
  ≥ 100.000 €) y Resolución de la IGG de 1/10/2024 `DOGV-2024-10419`; Decreto 132/2024
  `DOGV-2024-10160` (sistema de alertas, mapas de riesgo).
- Transparencia: Decreto 105/2017 `DOGV-2017-7496`.

No localizado: **reglamento de la Ley 1/2022** de transparencia (no existe en el DOGV a
2026-12-10; sigue aplicándose el Decreto 105/2017 en lo compatible) ni, en búsquedas por
título, otra norma de la IGG de 2023-2026 sobre fiscalización distinta de las anteriores.

### Limitaciones

- API no documentada: puede cambiar sin aviso (comprobar `main.*.js` si falla). Códigos de
  error no estándar (435/440 con JSON de error).
- La búsqueda es por relevancia, no por frase exacta, salvo con `soloTitulo: true`; `buscar`
  no usa caché (POST).
- Las respuestas GET se cachean en `data/cache/` sin caducidad: para refrescar una versión
  consolidada hay que borrar la caché.
- Normas antiguas sin consolidar pueden venir en texto plano (sin cursivas): el troceado
  depende entonces sólo de la secuencia de rúbricas.
- Las firmas sin línea de fecha (p. ej. resoluciones) quedan al final del último precepto.
- Valor jurídico: sólo el DOGV publicado (PDF firmado); la versión consolidada es informativa.
