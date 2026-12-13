# Financiación pública de partidos y grupos políticos

- **Fecha:** 13-12-2026.
- **Módulo:** `ingest/financiacion_publica_partidos.py` (tests en `tests/test_financiacion_publica_partidos.py`).
- **Descarga:** `data/raw/financiacion_publica_partidos/` (`dogv/`, `corts/`, `valencia/`, `diputacion_alicante/`, `ayuntamiento_alicante/`, `diputacion_valencia/`).
- **Semillas:** `data/semillas/financiacion_publica_partidos/`.

Esta página completa el inventario de `docs/fuentes/financiacion_partidos.md` con la parte de **dinero público**: subvenciones electorales, subvenciones a los grupos de Les Corts y dotaciones a los grupos de las entidades locales. Solo se guardan entidades (partidos, grupos y administraciones), nunca personas.

```bash
uv run python -m ingest.financiacion_publica_partidos                 # descarga y extrae todo
uv run python -m ingest.financiacion_publica_partidos dogv corts      # solo algunos bloques
uv run python -m ingest.financiacion_publica_partidos --sin-red       # reprocesa data/raw
```

Las descargas usan `ingest/http.py` (User-Agent genérico) con 1,1 s entre peticiones, y 10 s en `www.alicante.es`, que declara `Crawl-delay: 10`.

## robots.txt (comprobados el 13-12-2026)

| Dominio | Resultado | Uso |
|---|---|---|
| `dogv.gva.es` | Permisivo salvo `/datos/` (PDF) y algunas URL sueltas | Se usa la API JSON `/dogv-portal` (`legal/dogv.py`), nunca los PDF |
| `www.cortsvalencianes.es` | Permisivo (Drupal estándar) | API del BOCV (`/publicaciones-CV/`) y páginas de transparencia |
| `www.valencia.es` | Prohíbe `/-/` en la raíz y algunas carpetas; permite `/-/content/` | Páginas de «dotación económica grupos políticos» y PDF de `/documents/` |
| `abierta.diputacionalicante.es` | `Disallow:` vacío | Página de grupos políticos, API WordPress y XLSX |
| `www.diputacionalicante.es` | `Disallow:` vacío | No hizo falta |
| `www.alicante.es` | `Crawl-delay: 10` | Tres PDF con 10 s de pausa |
| `www.dival.es` | Permisivo (Drupal estándar); **ahora responde** | Páginas `presupuesto-AAAA` y PDF del presupuesto de gastos |
| `pre-portal.dival.es` | 401 (requiere autenticación) | No se usa |
| `www.dipcas.es` / `transparencia.dipcas.es` | Permisivos | Se exploraron; no publican las dotaciones |
| `dipcas.sedelectronica.es` | `Disallow: /*` | **No se usa**: allí están los documentos del portal de transparencia de Castellón |
| `datosabiertos.dipcas.es` | Prohíbe `/explore/download` | No se usa |
| `www.castello.es` | Prohíbe `ClaudeBot`, `anthropic-ai` y `Claude-Web`; `Content-Signal: ai-train=no, use=reference` | **No se usa** |
| `www.elche.es` | Prohíbe `/doc/` (donde están los documentos) | **No se usa** |
| `torrent.es` | Permisivo | Se leyó el reglamento de 2026: no fija importes |

No se ha usado `gvaoberta.gva.es` ni `www.gva.es`.

## A. Subvenciones electorales de Les Corts (DOGV)

**Fuente.** Para cada elección, la Conselleria de Hacienda publica una orden con las cantidades actualizadas de los arts. 40-42 de la Ley 1/1987, Electoral Valenciana:

| Elección | Orden | €/escaño | €/voto | Límite €/habitante |
|---|---|---|---|---|
| 24-5-2015 | Orden 5/2015 (DOGV 2015/3035) | 12.786,29 | 0,64 | 0,26 |
| 28-4-2019 | Orden 3/2019 (DOGV 2019/2464) | 13.387,25 | 0,67 | 0,27 |
| 28-5-2023 | Orden 5/2023 (DOGV 2023/3817) | 13.923,00 | 0,70 | 0,28 |

Además, la Resolución de 3-4-2019 (DOGV 2019/3520) amplía la línea S1643 «Subvención a partidos políticos para gastos electorales» hasta 843.025,97 € y publica el **anticipo por partido**: PP 256.882,44 €, PSOE 194.700,72 €, Compromís 168.128,75 €, Cs 114.343,60 € y Podemos 108.970,46 €. Para 2015 y 2023 no hay una resolución equivalente en el DOGV.

Las disposiciones se localizan con `legal.dogv.buscar` («gastos electorales», «partidos políticos para gastos electorales»), sumadas a una lista fija, y se leen con `GET /disposicion/{id}`. El JSON se guarda en `raw/dogv/`.

**Lo que no está en el DOGV:**
- **Concesiones, anticipos de 2015 y 2023 y liquidaciones por partido.** Están en la BDNS (tabla `subvenciones`): «Subvención gastos electorales partidos políticos-elecciones 23» y «Liquidación…» (2023-2024).
- **Subvención anual de funcionamiento a partidos.** La BDNS registra concesiones de la Subsecretaría de Justicia e Interior en 2022-2026 («Subvención gastos funcionamiento partidos políticos»: PP 696.839 €, PSOE 552.896 € y Vox 238.787 € en 2024-2026). No hay orden de bases ni resolución en el DOGV: las búsquedas «funcionamiento ordinario», «gastos de funcionamiento de partidos» y «partidos políticos con representación» no devuelven nada pertinente. Es una línea nominativa de la ley de presupuestos, y la fuente es la BDNS.

**`subvenciones_electorales.parquet`** (46 filas: 2015, 2019 y 2023). Formato largo: `eleccion`, `fecha_eleccion`, `ambito` (Comunitat Valenciana o la circunscripción), `partido`, `beneficiario`, `concepto`, `importe`, `unidad`, `detalle`, `tipo_disposicion`, `signatura`, `fecha_publicacion` y `url`.

Valores de `concepto`:
- `subvencion_por_escano`, `subvencion_por_voto_candidatura_con_escano` y `subvencion_por_voto_3pct`;
- `limite_gasto_por_habitante` y `limite_gasto_circunscripcion`;
- `anticipos_disponibles_desde` (la fecha va en `detalle`) y `linea_presupuestaria`;
- `anticipos_total`, `dotacion_linea_inicial`, `dotacion_linea_aumento` y `dotacion_linea`;
- `anticipo_inicial`, `anticipo_aumento` y `anticipo`, por partido.

El DOGV trae una errata, «155.762.46 euros» (Castellón, 2019), que `euros()` corrige.

## B. Grupos parlamentarios de Les Corts

**Importes.** Las bases de ejecución del presupuesto de Les Corts (disposición adicional segunda) fijan cada año la subvención de cada grupo:
- **parte fija:** 10.500 € al mes por grupo;
- **parte variable por diputado:** 1.400 €/mes hasta 2023, 1.480 € en 2024 y 2.580 € desde 2025;
- **hasta 2024, parte variable por contratación de personal:** de 1.022,63 € a 1.100 € por diputado y mes. En 2025 desaparece y se integra en la parte por diputado.

Se publican en el BOCV. El módulo descarga con `ingest.declaraciones_bienes.descargar_pdf` los números con el presupuesto de cada ejercicio (`BOCV_PRESUPUESTOS`: 2016 IX00041000 … 2026 XI00177000). El parser lee las tablas en castellano y en valenciano y, cuando están las dos, se queda con la castellana.

**`grupos_parlamentarios.parquet`** (216 filas, ejercicios 2016-2026, de 4 a 6 grupos por año). Columnas: `ejercicio`, `periodo`, `grupo`, `partido`, `nif` (del grupo), `diputados`, `concepto`, `importe_unitario_mes`, `importe_mensual`, `importe_periodo`, `idioma`, `fuente` y `url`. Los conceptos son `fija`, `variable_diputados`, `variable_personal` y `total`.

El total presupuestado ronda los 3,5 M€ al año (3,57 M€ en 2024-2026).

Advertencias:
- **2019** solo cubre hasta el 30-6-2019 (`periodo = "hasta 30/06/2019"`), por las elecciones de abril. No se ha localizado en el BOCV el acuerdo de la nueva legislatura para el segundo semestre.
- **2023** usa la composición de la legislatura X durante todo el año, aunque en junio cambió.
- No se guardan las asignaciones de aparcamiento ni la subvención extraordinaria de asistencia personal (2026).

**Cuentas de los grupos.** El portal de transparencia publica las cuentas de cada grupo desde 2015 («Gastos presupuestados y realizados»). **`cuentas_grupos_parlamentarios.parquet`** (62 filas) es solo el inventario: `grupo`, `partido`, `ejercicio`, `documento` y `url`. No se extraen cifras porque cada grupo usa un formato distinto y varios PDF son escaneados.

El control financiero de la Intervención de Les Corts (2022-2025) solo publica los planes de control, sin importes. Los informes de la Sindicatura sobre las subvenciones a los grupos están en la prioridad alta del inventario general.

## C. Dotaciones a grupos políticos locales

**`dotaciones_grupos_locales.parquet`** (302 filas). Columnas: `administracion` (código INE de 5 cifras o `DIP03`/`DIP12`/`DIP46`, la misma clave que `warehouse/build.py`), `codigo_ine`, `nombre_administracion`, `ejercicio`, `periodo`, `grupo`, `partido`, `nif` (del grupo), `concejales`, `concepto`, `importe`, `criterio_fijo`, `criterio_variable`, `criterio_variable_unidad`, `fuente` y `url`.

### Ayuntamiento de València (46250): 105 filas, 2015-2024

**Fuente.** Tres páginas de valencia.es («Período 2023-2027», «Subvenciones 2019-2022» y «Subvenciones 2012-2018»). Se descargan los informes de la Intervención General sobre la justificación de las dotaciones.

**Conceptos:**
- **`asignado`:** importe por grupo, con su NIF y, cuando el informe trae el cuadro de reparto (desde 2019), los concejales y los criterios. El fijo es de 4.000 € anuales por grupo en 2019 y de 4.304,03 € en 2023-2024. El variable es de 382 € al mes por concejal en 2019 y de 411,04 € en 2023-2024.
- **`justificado`:** lo que el grupo justificó ante la Intervención.
- **`reintegro`:** las devoluciones de fin de mandato, por ejemplo 16.313,57 € en 2019 o 114.574,92 € del PP en 2015.

En los periodos parciales (años electorales), `criterio_fijo` es el importe prorrateado.

**Huecos:**
- Los informes de 2012, 2013 y 2014 son escaneados, sin capa de texto. No hay OCR instalado.
- Faltan los justificados de 2016-2018, que esos informes dan en otro formato.
- En 2024 falta la actualización adicional de 5.399,64 €.

Las fichas de gastos (ODS/XLSX) y los estados contables de los grupos no se descargan. Pueden contener nombres de proveedores que son personas.

### Diputación de Alicante (DIP03): 173 filas, 2015-2023

**Fuente.** Hojas de cálculo anuales de `abierta.diputacionalicante.es/informacion-institucional-y-organizativa/grupos-politicos/`. Aplicación presupuestaria 27.9121.4850000; el crédito era de 318.435 € en 2020-2023.

**Conceptos:**
- **2015-2017:** `dotacion_neta` (dotación tras renuncias y reintegros).
- **Desde 2018:** `presupuestado`, `solicitado`, `renunciado`, `reintegrado` y `abonado`, por periodo. En 2019 y 2023 hay dos periodos, uno antes y otro después de la constitución de la nueva corporación.

Los importes son múltiplos de 8.165 € por diputado, pero el reglamento orgánico (2013, modificado en 2019) no está en las hojas, así que `criterio_*` queda vacío. El portal también publica la contabilidad de los grupos de 2020-2022 en PDF; no se extrae.

### Ayuntamiento de Alicante (03014): 17 filas

**Fuente.** El acuerdo de la Junta de Gobierno de 15-9-2026, con el reparto de 2026: 3.000 € por grupo más 1.500 € por concejal, 58.500 € en total. Las bases de ejecución de 2024 y 2025 (base 24.ª bis) fijan los mismos criterios.

**Conceptos:**
- `asignado`, `asignado_fijo` y `asignado_variable`, por grupo, en 2026;
- `criterio_bases`, sin grupo, en 2024 y 2025.

No se han localizado los acuerdos de reparto de años anteriores.

### Diputación de Valencia (DIP46): 6 filas, 2020-2025

**Fuente.** dival.es ahora responde. Las bases de ejecución (base 32) solo dicen que el importe «serà el que determine el Ple» y regulan los anticipos. El acuerdo de configuración de los grupos (28-7-2023) no trae importes.

**Lo que se guarda.** El crédito inicial del subprograma 912.01 «Funcionament dels grups polítics», económica 482.00 «Altres transferències», según el presupuesto de gastos: 211.375 € en 2020 y 206.217,53 € en 2021-2025. Va como `credito_inicial_48200`, sin grupo.

**Huecos.** El PDF de 2019 es escaneado. 2017-2018 no tienen el presupuesto de gastos enlazado con el mismo nombre. No hay reparto por grupo publicado.

### Sin datos

- **Diputación de Castellón (DIP12):** el portal de transparencia redirige los documentos a `dipcas.sedelectronica.es`, cuyo robots.txt lo prohíbe todo. La web y el portal no publican las dotaciones.
- **Castelló de la Plana (12040):** su robots.txt prohíbe a los agentes de Anthropic.
- **Elche (03065):** su robots.txt prohíbe `/doc/`, donde están los documentos.
- **Torrent (46244):** aprobó en julio de 2026 un régimen regulador de las dotaciones, con modelos de cuenta justificativa. La cuantía la fija el Pleno al inicio del mandato y no se ha localizado ese acuerdo.
- **Otros grandes ayuntamientos:** no se han revisado en esta ronda. Varios registran las asignaciones en la BDNS (Ontinyent, Torrent, Paiporta, Dénia, La Vall d'Uixó…; ver `subvenciones`).

## Usos previstos

- **Indicador 4 del inventario general** (subvenciones electorales frente a resultados): las cuantías por escaño y voto × `ingest/electoral.py`, comparadas con lo concedido y liquidado en la BDNS y con los anticipos de 2019.
- **Indicador 3** (asignaciones a grupos municipales):
  - importe por concejal frente a pares;
  - reintegros y renuncias en proporción a lo asignado;
  - administraciones que pagan y no registran las asignaciones en la BDNS;
  - NIF de grupo frente a NIF de partido en la BDNS (los NIF de los grupos de València y de Les Corts están en las semillas).
- **Grupos de Les Corts:** las subvenciones por grupo y ejercicio sirven de denominador para las incidencias de la Sindicatura.

## Pendiente

- OCR de los informes de València de 2012-2014 y del presupuesto de Dival de 2019.
- Acuerdo del Pleno de la Diputación de Valencia con el reparto por grupo. Probablemente está en las actas, en la sede electrónica.
- Acuerdo de Les Corts sobre las subvenciones del segundo semestre de 2019 (legislatura X).
- Otros ayuntamientos de más de 50.000 habitantes con portal propio (Gandia, Paterna, Sagunto, Benidorm, Torrevieja, Orihuela…).
