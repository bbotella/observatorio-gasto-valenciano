# Fuentes: presupuestos y ejecución presupuestaria

Fase 0. Última revisión: 2026-12-10. Código: `ingest/hacienda_eell.py`, `ingest/gva_ckan.py`, `ingest/gva_historico.py`.
Tests: `tests/test_presupuestos.py` (fixtures en `tests/fixtures/presupuestos/`).

## Formato largo normalizado

Las dos fuentes se convierten al mismo esquema:

| columna | significado |
|---|---|
| `entidad_codigo` | EELL: código BDGEL de Hacienda (`46250AA000`). GVA: `cd_org_ent` (`G001` = Generalitat, `0020` = IVAJ…) |
| `entidad_nombre` | nombre de la entidad principal |
| `provincia` | `03`, `12`, `46` (nulo en GVA) |
| `anio` | ejercicio |
| `fase` | `inicial`, `definitivo`, `comprometido` (solo GVA), `reconocido`, `pagado`, `pagado_cerrados` (solo liquidaciones EELL) |
| `tipo` | `ingreso` / `gasto` |
| `clasificacion` | `economica` / `programa` / `organica` (secciones GVA, ver B2) |
| `codigo`, `descripcion` | código y literal de la partida |
| `importe` | euros |
| `nivel` | profundidad del código (económica: 1 capítulo, 2 artículo, 3 concepto, 4 subconcepto; programas EELL: 1 área, 2 política, 3 grupo de programas, 4 programa, 5 subprograma) |
| `capitulo` | en `programa`, el capítulo económico cruzado |
| `codigo_ine` | (EELL) código INE de 5 dígitos si la entidad es un ayuntamiento |
| `ente_codigo`, `ente_nombre` | (EELL) ente dependiente cuando `consolidado=False` |
| `poblacion` | (EELL) población del inventario de Hacienda |
| `mes` | (GVA) mes del acumulado |
| `fuente` | `conprel_presupuestos`, `conprel_liquidaciones`, `gva_nefis_gastos`, `gva_nefis_ingresos`, `sindicatura_cuenta_general`, `hacienda_ccaa_liquidacion`, `hacienda_ccaa_mensual` |

Correspondencia de fases: ingresos `inicial/definitivo` = previsiones; `reconocido` = derechos reconocidos netos;
`pagado` = recaudación líquida. Gastos: créditos iniciales/definitivos, obligaciones reconocidas, pagos líquidos.

**Cuidado con los dobles conteos:** los datos EELL traen todos los niveles de la jerarquía; antes de sumar hay que
filtrar por `nivel` (p.ej. `nivel == 1` para capítulos/áreas). Además, las filas `economica` y `programa` son dos
vistas del mismo gasto: no se suman entre sí. Por defecto se descartan importes 0.

---

## A. Entidades locales — Ministerio de Hacienda (SGFAL), CONPREL

- **Web**: https://serviciostelematicosext.hacienda.gob.es/SGFAL/CONPREL
- **Descarga directa** (sin sesión ni formulario):
  `https://serviciostelematicosext.hacienda.gob.es/SGFAL/CONPREL/Consulta/DescargaFichero?CCAA=&TipoDato={Presupuestos|Liquidaciones}&Ejercicio={AAAA}&TipoPublicacion=Access`
  → ZIP de ~55 MB con un `.accdb` (Access 2007+) de 300-450 MB con **todas** las EELL de España.
  - `TipoPublicacion=Definitiva&CCAA=17` → XLS con agregados por tipo de entidad de la CV (no por entidad; útil para validar).
  - `TipoPublicacion=Avance` → Excel agregado nacional/CCAA del último ejercicio (provisional).
  - Ejercicios disponibles: `POST /Consulta/RecargarComboEjercicioPorPublicacion` (`tipoDato=...`) → JSON.
- **Metodología**: `Consulta/DescargaFicheroMetodologico?idFichero=809` (estructura Access) y `=814` (nota general). Copia en `data/raw/hacienda_eell/`.
- **Cobertura temporal** (a 2026-12-10): presupuestos 2002-2026 (2026 en avance), liquidaciones 2002-2024 definitivas
  y 2025 en avance (actualizado 30/11/2026). Para 2019-hoy: presupuestos 2019-2026 y liquidaciones 2019-2024 (+2025 avance).
- **Cobertura CV (2023)**: liquidaciones de 599 entidades principales (536 de 542 ayuntamientos, 3 diputaciones,
  51 mancomunidades, 7 EATIM, 2 áreas metropolitanas). Presupuestos: 593 (539 ayuntamientos). Faltan las entidades que
  no rindieron la información al Ministerio (esto mismo es un indicador de riesgo).
- **Licencia**: reutilización de información del sector público (Ley 37/2007; aviso legal de hacienda.gob.es; citar la fuente).

### Tablas del Access (ejercicios ≥2010)

| tabla | contenido |
|---|---|
| `tb_inventario` | `id` (entidad principal), `codbdgel`, `nombreppal`, `idente` (ente: la propia entidad u OO.AA./EPE), `codente`, `nombreente`, `nsec`, `poblacion`, `estado` |
| `tb_economica` / `tb_economica_cons` | por ente / consolidado: `id`, (`idente`), `tipreig` (I/G), `cdcta` (capítulo `1`, artículo `12`, concepto `121`, subconcepto `121.00`) e importes |
| `tb_funcional` / `tb_funcional_cons` | gastos por programa (`cdfgr`, todos los niveles) × capítulo (`cdcta`), `importe` |
| `tb_remanente` | remanente de tesorería (solo liquidaciones) — no normalizado aún |
| `tb_cuentasEconomica`, `tb_cuentasProgramas`, `tb_cuentasRemanente` | literales de las cuentas |
| `tb_Provincias`, `tb_CCAA` | catálogos |

Importes: presupuestos → `importe` = créditos/previsiones **iniciales**. Liquidaciones → `imported` (definitivos),
`importer` (reconocido), `importel` (pagado/recaudado corriente), `importec` (pagado/recaudado de cerrados).
En `tb_funcional` de liquidaciones `importe` = obligaciones reconocidas (comprobado: suma por áreas == suma por capítulos).
Los códigos `4t` y `7t` de ingresos son "ajustes de consolidación".

### Identificador de entidad

`codbdgel` (10 caracteres) = provincia (2) + ordinal/municipio INE (3) + tipo (2) + ordinal (3).
Tipos: `AA` ayuntamiento, `DD` diputación, `MM` mancomunidad, `AE` entidad local menor, `TT` área metropolitana,
`GG` agrupación, `RR` comarca. Dependientes: `XV`/`XO`/`XL` OO.AA., `XI` EPE. En ayuntamientos los 5 primeros
caracteres son el **código INE** (sin dígito de control). Filtro CV: `codbdgel[:2] in {'03','12','46'}`.

### Lectura del .accdb (no hay CSV por entidad)

No existe alternativa CSV oficial por entidad. Opciones:
1. **`brew install mdbtools`** (recomendado, `mdb-export` vuelca CSV en segundos). `leer_tabla_accdb` lo usa si está en el PATH.
2. **`access-parser`** (Python puro, sin binarios): `uv add access-parser`. Funciona con estos .accdb (verificado con
   2023), pero tarda ~3,5 min por año (presupuestos + liquidaciones) y usa ~2 GB de RAM. Mientras no se añada a
   `pyproject.toml` puede usarse con `uv run --with access-parser ...`.

`extraer_cv(anio, tipo)` hace la extracción una sola vez y guarda un parquet filtrado a la CV en
`data/raw/hacienda_eell/{Tipo}{AAAA}_cv/` (~5 MB por año); `cargar_presupuestos_eell` encadena todo.

### Validación hecha (liquidación 2023)

- Obligaciones reconocidas: suma por capítulos == suma por áreas de gasto (7.873 M€ total EELL CV).
- Derechos reconocidos cap. 1 de ayuntamientos: 2.286 M€ vs 2.306 M€ del XLS agregado CCAA 17: el agregado del
  Ministerio está "elevado" (estima las entidades que no rinden), diferencia ~0,9 %.

### Limitaciones

- Desfase: la liquidación del año N se publica a finales de N+1/N+2. No hay datos por entidad de ejecución trimestral:
  Hacienda solo publica la ejecución trimestral agregada por CCAA y las 6 ciudades >500.000 hab. (Valencia incluida)
  (https://www.hacienda.gob.es/es-ES/CDI/Paginas/InformacionPresupuestaria/InformacionEELLs/Consultaejecprestrimestral.aspx;
  datos.gob.es: e05250001-ejecuciones-trimestrales-de-los-presupuestos-de-la-entidades-locales). Una solicitud de
  datos desagregados fue rechazada por requerir cambiar la Orden HAP/2105/2012.
- Las liquidaciones no traen créditos iniciales: se obtienen del fichero de presupuestos del mismo año.
- Consolidado excluye EPE y sociedades mercantiles; consorcios y sociedades no están.
- `poblacion` del inventario es 0 para diputaciones/mancomunidades.
- Datos auto-declarados por las entidades (calidad desigual; algunas cifras incoherentes).

---

## B. Generalitat Valenciana — dadesobertes.gva.es (CKAN)

API: `https://dadesobertes.gva.es/api/3/action/{package_search|package_show|datastore_search}`.
Los recursos con `datastore_active=true` se pueden paginar vía `datastore_search` (implementado). Licencia de todos los
listados: **CC BY 4.0**.

| dataset | contenido | periodo | formato | uso |
|---|---|---|---|---|
| [`sec-nefis-visor-2024`](https://dadesobertes.gva.es/dataset/sec-nefis-visor-2024), `-2025`, `-2026` | Ejecución presupuestaria **mensual acumulada** de la Generalitat y sus OO.AA. Gastos: orgánica (ente/sección/centro gestor) × económica (subconcepto) × programa; fases `im_ci`, `im_cd`, `im_comp`, `im_recon`, `im_pag`. Ingresos: `im_prev_i`, `im_prev_d`, `im_recon`, `im_ingres` | 2024-2026 (mensual) | CSV `;` UTF-8 (~150 MB/año gastos), JSON, XML, DataStore | **normalizado** (`gva_ckan.cargar_ejecucion_gva`) |
| [`tes-mov-cont-nostd-2025`](https://dadesobertes.gva.es/dataset/tes-mov-cont-nostd-2025), `-2026` | Movimientos contables (pagos) de Presidencia, consellerias y OO.AA.: orgánica, subconcepto, fechas de registro de factura y de pago, **nombre del tercero**, endosatario, importe pagado | 2025- (ZIP mensual) | CSV/JSON/XLSX/XML en ZIP | pagos por proveedor, plazos de pago, endosos |
| [`tes-caja-fija-2007`](https://dadesobertes.gva.es/dataset/tes-caja-fija-2019) … `-2026` | Pagos por anticipos de caja fija: conselleria, centro gestor, económica, nº y descripción de factura, fecha, **tercero**, importe | 2007-2026 | CSV, DataStore | fraccionamiento de gasto menor, concentración de proveedores |
| [`hac-pmp-proveedores-2014-2023`](https://dadesobertes.gva.es/dataset/hac-pmp-proveedores-2014-2023), [`hac-pmp-proveedores`](https://dadesobertes.gva.es/dataset/hac-pmp-proveedores) | Deuda comercial: periodo medio de pago mensual por ente del sector público GVA (`inventario`, ratios de operaciones pagadas/pendientes) | 2014-2026 | CSV, DataStore | `gva_ckan.cargar_pmp_proveedores` (12.675 filas) |
| [`eco-pmp-subvenciones-2015-2023`](https://dadesobertes.gva.es/dataset/eco-pmp-subvenciones-2015-2023), [`eco-pmp-subvenciones`](https://dadesobertes.gva.es/dataset/eco-pmp-subvenciones) | PMP a beneficiarios de subvenciones | 2015-2026 | CSV | — |
| [`sec-mapets`](https://dadesobertes.gva.es/dataset/sec-mapets) | Directorio de 536 EELL de la CV: `codigo_ine`, contacto, URL portal de transparencia / datos abiertos / acceso a la información / código de buen gobierno | actual | CSV, GeoJSON | maestro de entidades e indicadores de transparencia |
| `atv-drets-i-ingressos` | Estadísticas tributarias de la ATV | — | — | secundario |

### Limitaciones GVA

- **No hay ejecución presupuestaria de la GVA 2019-2023 en CKAN** (solo desde 2024). Alternativas para cubrir el hueco:
  Cuenta General de la Generalitat (IGGV, PDF), visor NEFIS (https://gvaoberta.gva.es/va/visores/visor-nefis,
  posiblemente con histórico) y la ejecución presupuestaria mensual de las CCAA del Ministerio de Hacienda (agregada).
  Pendiente de investigar en Fase 1. → **Resuelto: ver sección B2** (Sindicatura + Hacienda).
- Solo Generalitat y OO.AA.; el resto del sector público instrumental (EPE, sociedades, fundaciones, consorcios) no está
  en NEFIS (sí en PMP).
- Ingresos parecen no recoger íntegramente las operaciones financieras (reconocido 23,5 mM€ vs 33,2 mM€ de gasto en 2024).
- La clasificación por programas de la GVA (`311B`) no es la de las EELL (Orden EHA/3565/2008); no son comparables.
- Los importes NEFIS son acumulados: usar el último mes (`mes=None`) para el anual; restar meses para flujos mensuales.

---

## B2. Generalitat 2019-2025: ejecución histórica (`ingest/gva_historico.py`)

Revisión 2026-12-10. Tests: `tests/test_gva_historico.py` (fixtures en `tests/fixtures/gva_historico/`).

### Búsqueda realizada (qué NO hay)

- **dadesobertes.gva.es**: `package_search` con `ejecucion`, `execucio`, `pressupost(os)`, `presupuesto`, `nefis`,
  `liquidacion/liquidació`, `obligaciones/obligacions`, `cuenta/compte general`, `créditos`, prefijos `sec-*`/`hac-*`,
  grupos `hacienda`, `sector-publico`, `economia`, y `package_show` de `sec-nefis-visor-2015…2023`: **solo existen
  `sec-nefis-visor-2024/2025/2026`**. Tampoco hay presupuesto aprobado por sección en CKAN.
- **datos.gob.es**, publisher `A10002983` (1.327 datasets): solo los NEFIS 2024-2026. El dataset
  `e05250001-ejecucion-presupuestaria-mensual-de-las-comunidades-autonomas` no existe en el catálogo; los datos están en
  la aplicación CIMCANET de Hacienda (abajo).
- `www.hacienda.gob.es` estaba en mantenimiento (302 a `portalmantenimiento.hacienda.gob.es`, copia estática);
  las aplicaciones de descarga en `serviciostelematicosext.hacienda.gob.es/SGCIEF` funcionan.

### Fuentes normalizadas (de más a menos desagregada)

| `fuente` | origen | perímetro | desagregación | fases | años |
|---|---|---|---|---|---|
| `sindicatura_cuenta_general` | Sindicatura de Comptes, [Dades individuals i agregats](https://www.sindicom.gva.es/dades-individuals-i-agregats) (`/va/badespav1?category=…&year=…`), un XLS/XLSX por entidad | Administración de la Generalitat (`G001`), sus **secciones** y cada **OO.AA.** | AG y OO.AA.: capítulo (gastos e ingresos). Secciones: sección × capítulo (gastos) | gastos: inicial, definitivo, comprometido, reconocido, pagado; ingresos: inicial, definitivo, reconocido, pagado (recaudación neta) | 1983-2025 (OO.AA. 2025 sin XLS aún) |
| `hacienda_ccaa_liquidacion` | Hacienda, [Liquidación de presupuestos de las CC.AA.](https://serviciostelematicosext.hacienda.gob.es/SGCIEF/PublicacionLiquidaciones/aspx/menuInicio.aspx), datos consolidados CA 17 | consolidado (AG + OO.AA. + entes con presupuesto limitativo, sin transferencias internas) | capítulo; área (nivel 1) y política de gasto (nivel 2) × capítulo (`clasificacion='programa'`, solo reconocido) | inicial, definitivo, reconocido, pagado | 2002-2024 |
| `hacienda_ccaa_mensual` | Hacienda, [CIMCANET](https://serviciostelematicosext.hacienda.gob.es/SGCIEF/Cimcanet/aspx/consulta/consulta.aspx) ejecución mensual, fichero de la CA 17 | consolidado, **datos homogeneizados** | capítulo | inicial, definitivo, comprometido, reconocido, pagado, pagado_cerrados | 2010-hoy (por mes; diciembre `(A)` preferido a `(P)` provisional) |

Columnas: las de `gva_ckan.COLUMNAS` (se concatenan con NEFIS). Convenciones:

- `entidad_codigo`: `G001` = Administración de la Generalitat (igual que NEFIS); OO.AA. con el código NEFIS
  (`0053` LABORA…) casado por nombre (`CODIGOS_NEFIS`), si no `SC` + código Sindicatura (`SC21403` = AVFGA);
  `CA17` = consolidado de Hacienda.
- Secciones: `clasificacion='organica'`, `codigo` = sección (`'10'` Sanidad, `'19'` Deuda…), `descripcion` = denominación
  del año, `capitulo` = capítulo, `nivel=1`. Las denominaciones y el número de secciones cambian con cada Consell
  (18 secciones en 2019, 21 en 2022-2023, 19-20 en 2024-2025): comparar por sección exige una tabla de equivalencias.
- Liquidaciones anuales con `mes=12`. Importes en euros (Hacienda publica en miles → ×1.000). Se descartan importes 0.
- `nefis_por_capitulo(nefis)` agrega la vista económica NEFIS a capítulo y `nefis_por_seccion(csv_bruto)` reconstruye
  sección × capítulo de NEFIS (que `gva_ckan.normalizar_ejecucion` no conserva) para comparar con la Sindicatura.
- `cuadre(df)` totaliza por fuente/año/entidad las filas económicas de capítulo.
- **No sumar fuentes entre sí** (se solapan) ni las vistas `economica` y `organica` de `G001` (mismo gasto).

Uso: `gva_historico.cargar_historico(range(2019, 2026))` (descarga ~120 ficheros, ~15 MB, en `data/raw/gva_historico/`).

Obligaciones reconocidas (M€):

| año | Sindicatura G001 | Hacienda liquidación consolidada | CIMCANET dic. |
|---|---|---|---|
| 2019 | 22.834,9 | 23.081,9 | 22.935,9 |
| 2020 | 26.039,0 | 26.279,6 | 26.133,3 |
| 2021 | 27.773,6 | 28.051,9 | 27.899,8 |
| 2022 | 27.790,2 | 28.267,5 | 28.095,0 |
| 2023 | 28.156,5 | 28.483,1 | 28.372,7 |
| 2024 | 32.308,7 | 32.601,6 | 32.442,5 |
| 2025 | 33.896,8 | — | 34.254,4 |

### Cuadre 2024 con NEFIS (obligaciones reconocidas de gastos)

| concepto | M€ |
|---|---|
| NEFIS `G001` (Generalitat) | 32.308,71 |
| Sindicatura `G001` | 32.308,71 (diferencia 0,00 en las 5 fases; también **idéntico sección a sección** y en los 11 OO.AA.) |
| NEFIS total (G001 + 11 OO.AA., sin consolidar) | 33.213,19 |
| + AVFGA (Agència Valenciana de Foment i Garantia Agrària, OA que **no está en NEFIS**) | 258,14 → 33.471,33 (Sindicatura) |
| Hacienda liquidación consolidada CA17 | 32.601,61 (−611,58 vs NEFIS total; −869,72 vs perímetro Sindicatura) |
| Hacienda CIMCANET dic. 2024 (A) | 32.442,51 (−159,10 vs liquidación) |

Motivos: (1) **perímetro**: NEFIS no incluye AVFGA (gestiona el FEAGA; 258 M€ en 2024). (2) **consolidación**:
Hacienda elimina las transferencias internas Generalitat → OO.AA. (cap. 4: 8.100,8 → 7.312,2; cap. 7: 1.117,2 → 1.037,5).
(3) **homogeneización** CIMCANET (ajustes sobre FEAGA/PAC, intermediación financiera local) y dato de avance: −117 M€
en cap. 4 y −43 M€ en cap. 7 respecto a la liquidación. Para series 2019→2025 comparables con NEFIS usar
**Sindicatura `G001`** (mismo perímetro y cifras exactas) y, para el conjunto, Sindicatura `G001` + OO.AA.
(sin consolidar, como NEFIS) excluyendo `SC21403` si se quiere el perímetro NEFIS.

### Limitaciones

- La Sindicatura solo da capítulo (no artículo/concepto, ni programa) por sección; el detalle subconcepto × programa
  × centro gestor solo existe en NEFIS (2024-). Hacienda da artículo/concepto consolidado (`DescargaGastosDC`, solo
  reconocido/pagado; no normalizado) y áreas/políticas de gasto (clasificación funcional estatal, no los programas GVA).
- Las secciones no incluyen OO.AA. (cada OA tiene su propia liquidación). ISEACV y el Institut de la Memòria
  Democràtica figuran como OO.AA. pero sin cuentas propias publicadas (integrados en la AG).
- OO.AA. 2025: la Sindicatura aún no publica sus XLS (solo AG y secciones). Hacienda: liquidación 2025 no disponible;
  usar CIMCANET (consolidado).
- `descargar_liquidacion_ccaa` necesita la cookie de sesión de la aplicación (se obtiene visitando `menuInicio.aspx`);
  CIMCANET necesita enviar el formulario ASP.NET para conocer el nombre exacto del fichero (`Diciembre (A)` / `(P)`,
  `.xls` hasta 2021, `.xlsx` desde 2022).
- Hacienda también publica la liquidación sin consolidar por ente (`SeldescargaDF.aspx`: `17BB000` = AG, `17BL…`/`17BV…`
  OO.AA.) con capítulos y fases: redundante con la Sindicatura, no normalizado.
- Otras fuentes vistas: series temporales de la Sindicatura (`/series-temporals`, XLSX por sección 1983-2025, solo
  obligaciones reconocidas); PDFs de la Cuenta General en `hisenda.gva.es/auto/cuentageneral/web/{año}/` (sin
  índice navegable): no hace falta extraer PDF porque los XLS cubren lo mismo.

---

## C. Maestro de entidades locales de la CV

`hacienda_eell.entidades_cv()` → 542 municipios (141 Alicante, 135 Castellón, 266 Valencia) con `codigo_ine`,
`nombre`, `provincia`, `poblacion` (padrón), `dir3`, `dc` (dígito de control INE), `nif`, `estado_dir3`.

| fuente | URL | campos | notas |
|---|---|---|---|
| INE, Cifras oficiales de población (padrón), API Tempus | `https://servicios.ine.es/wstempus/js/ES/DATOS_TABLA/{2856|2865|2903}?nult=8&tip=AM` (Alicante, Castellón, Valencia) | código INE 5 dígitos (metadato `Municipios`), nombre, población total por año | `padron_ine()`; series hasta 01/01/2026 |
| DIR3 (SGAD), Listado de unidades EELL | `https://administracionelectronica.gob.es/ctt/resources/Soluciones/238/Descargas/Listado%20Unidades%20EELL.xlsx?idIniciativa=238&idElemento=2744` | `C_ID_UD_ORGANICA` (DIR3), nombre, tipo (`AY`, `DP`, `MC`…), provincia, NIF | `dir3_eell()`; ayuntamiento = `L01` + INE(5) + DC; diputaciones `L02…`. Actualización ~mensual |
| INE, Relación de municipios y códigos | `https://www.ine.es/daco/daco42/codmun/diccionario26.xlsx` | CODAUTO, CPRO, CMUN, DC, NOMBRE | No usado: `www.ine.es` no envía la cadena intermedia FNMT y httpx falla la verificación TLS (curl sí funciona) |
| Hacienda, BDGEL / Inventario de Entes del Sector Público Local | https://serviciostelematicosext.hacienda.gob.es/sgcief/InventarioBDGEL/Home/ConsultaBDGEL | entes dependientes, consorcios, sociedades, NIF, código INE | Consulta web; útil para el perímetro del sector público local (Fase 1) |
| GVA `sec-mapets` | ver arriba | código INE + URLs de transparencia | 536 entidades |

Limitaciones: el servidor de administracionelectronica.gob.es responde muy lento (timeout de httpx a veces); el XLSX
queda cacheado en `data/raw/entidades/`. Las mancomunidades y EATIM no tienen código INE municipal: se identifican por el
código BDGEL de Hacienda y por DIR3 (tipo `MC`/`EE`) cruzando por NIF.

## Dependencias

- Ninguna nueva para tests y para GVA/INE/DIR3 (polars, pandas, openpyxl, httpx ya están).
- Para leer los Access de Hacienda: `brew install mdbtools` **o** `uv add access-parser`.
- `xlrd` (añadida): lectura de los `.xls` antiguos de la Sindicatura y de CIMCANET (2019-2021).
