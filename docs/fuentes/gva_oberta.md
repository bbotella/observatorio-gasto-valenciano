# GVA Oberta (portal de transparencia de la Generalitat) y dadesobertes.gva.es

Módulo: `ingest/gva_oberta.py` · Tests: `tests/test_gva_oberta.py` · Fixtures: `tests/fixtures/gva_oberta/`

## Relación entre portales

- **GVA Oberta** (`https://gvaoberta.gva.es`) es el portal de transparencia (Liferay). Publica
  la mayoría de secciones en HTML, con PDF/XLSX adjuntos y algunos buscadores (portlets).
- **dadesobertes.gva.es** (CKAN, API `https://dadesobertes.gva.es/api/3/action/`) es el portal
  de datos abiertos. Las secciones de GVA Oberta con datos estructurados se vuelcan aquí, en la
  organización `generalitat-valenciana`, con prefijos `gob-` (convenios), `eco-gvo-`
  (contratos y subvenciones de GVA Oberta) y `sec-regia-` (grupos de interés). También se
  federan en datos.gob.es (`a10002983-...`).
- Licencia de los datasets CKAN: **CC BY 4.0** (`Creative Commons Attribution`).

### robots.txt y cortesía

- `gvaoberta.gva.es/robots.txt`: `User-agent: *` → `Allow: /`, pero **bloquea con
  `Disallow: /` a agentes de IA** (ClaudeBot, Claude-User, GPTBot, etc.). Por eso este
  reconocimiento **no ha navegado las secciones HTML** de GVA Oberta (solo se leyeron
  robots.txt y la portada para listar URLs). Las secciones HTML se documentan abajo como
  "no inspeccionadas"; su revisión es manual.
- `dadesobertes.gva.es/robots.txt`: `Crawl-Delay: 10` y `Disallow: /api/` para rastreadores.
  El módulo hace pocas llamadas a la API (`package_show`, cacheadas en `data/cache`) y
  descarga los CSV por la URL `/dataset/.../download/...`, con `PAUSA = 10` s entre
  descargas no cacheadas.

## Inventario de secciones

| # | Sección | Dónde | Formato | Cobertura | Estado |
|---|---|---|---|---|---|
| 1 | Registro de Convenios (Decreto 176/2014) | CKAN `gob-convenios-{AAAA}` | CSV `;` (DataStore activo) | 2013–2022 (2021 hasta 22/11/2021) | **Implementado** |
| 1b | Convenios 2023– | `gvaoberta.gva.es/es/convenios`, `/es/acords-i-convenis` | HTML (buscador) | ? | No inspeccionado (robots) |
| 2 | Encargos a medios propios | `gvaoberta.gva.es/es/encarrecs-a-mitjans-propis/{2015-2019,2019-2023,2023-2024,2024-2025}`, `/es/encarrecs-a-mitjans-propis-de-la-xi-legislatura-2025-`, `/es/comandes-de-gestio` | HTML (probablemente tablas/PDF por legislatura) | 2015– | **No en CKAN**; no inspeccionado (robots) |
| 3 | Registro Oficial de Contratos (REGCON) | CKAN `eco-gvo-contratos-{AAAA}`, `eco-contratos-dana` | CSV `;` (+JSON/XML en DANA) | 2013–2026, actualización diaria | **Implementado** |
| 4a | Actividades de influencia (REGIA): reuniones de grupos de interés con altos cargos | CKAN `sec-regia-actividades` (4 CSV), `sec-regia-grupos` | CSV | 2022– (semanal) | **Implementado** (`sec-regia-actividades`) |
| 4b | Altos cargos (fichas), organigrama | `gvaoberta.gva.es/es/el-consell`, `ficha-alto-cargo?articleId=...`, `/es/organigrama`, `/es/historic-consell` | HTML | legislatura actual + histórico | No inspeccionado (robots) |
| 4c | Retribuciones altos cargos / directivos | `/es/retribuciones`, `/es/alta-direccio-sanitat`, `/es/alta-direccio-fons-europeus`, `/es/personal-eventual` | HTML/PDF | ? | No inspeccionado |
| 4d | Declaraciones de bienes y actividades, compatibilidades | `/es/bon-govern-i-incompatibilitats`, `/es/compatibilidades` | PDF (presumible) | ? | No inspeccionado |
| 4e | Agenda de altos cargos | `/es/agenda`, `/agenda/buscador?fechaIni=AAAA-MM-DD&fechaFin=AAAA-MM-DD` (portlet `buscadoragenda_WAR_buscadoresADACportlet`) | HTML | ? | No inspeccionado |
| — | Otros relevantes vistos en portada | `/es/registre-oficial-contractes-gva`, `/es/visor-contractacio`, `/es/contratos-spi-gva`, `/es/emergencias`, `/es/contractes-programa`, `/es/obsequios`, `/es/viajes`, `/es/publicidad-y-promocion-institucional`, `/es/consulta-pagos-generalitat`, `/es/caja-fija`, `/es/movimientos-contables` | HTML | | |

Búsquedas CKAN sin resultados (dataset inexistente en dadesobertes): `encargos`, `encàrrecs`,
`medio(s) propio(s)`, `mitjans propis`, `comandes`, `altos cargos` (solo REGIA),
`retribuciones`, `declaraciones de bienes`, `nombramientos`, `personal eventual`,
`organigrama`, `obsequios`, `publicidad institucional`, `contratos programa`.

Otros datasets de GVA Oberta en CKAN **no tratados aquí**: `eco-gvo-subv-{2022..2026}`
(ayudas y subvenciones concedidas por la GVA, CSV mensuales de hasta 400 MB: complemento a
la BDNS, ver `docs/fuentes/subvenciones.md`).

## 1. Convenios (`gob-convenios-AAAA`)

Una fila del CSV por **convenio x parte firmante**. 67 columnas (castellano `_C_` y
valenciano `_V_`). Metadatos de campos en los `extras` del dataset CKAN.

Defectos del CSV que corrige `leer_csv_gva`:
- Entidades HTML numéricas (`O&#769;ptica`) cuyo `;` desplaza columnas → se sustituyen y se
  normaliza a NFC.
- Comillas sueltas dentro de campos no entrecomillados → se relee sin `quote_char`.
- Marcadores de vacío `SIN DATOS`, `SENSE SENYES`, `-1` → null.
- Importes con punto decimal (`3370901.14`); en REGCON con coma decimal: `_num` acepta ambos.

Salida `normalizar_convenios` (una fila por convenio; `data/raw/gva_oberta/convenios_*.jsonl`):

| Campo | Origen |
|---|---|
| `convenio_id` | `{EJERCICIO_CONV}-{COD_CONVENIO}` |
| `numero_registro` | `NUMERO_REGISTRO_CONV` (`0044/2022`) |
| `tipo_convenio` | `DESC_TIPODOCV_C_CONV`: Convenio singular / tipo / marco, Adenda, Protocolo general |
| `organo_codigo`, `organo_nombre`, `organo_tipo` | órgano GVA promotor (Conselleria, OA, entidad de derecho público, fundación, sociedad mercantil) |
| `objeto`, `materias` | `DESC_CONVENIO_C`, `DESC_MATERIAS_C_CONV` |
| `fecha_firma`, `fecha_fin_vigencia`, `plazo_vigencia`, `fecha_cierre` | fechas `dd/mm/aaaa` |
| `importe`, `obligaciones_economicas` | `IMPORTE_CONV` (0 = sin contenido económico, ~45 %) y texto libre |
| `entidad_externa` | `DESC_ENTIDAD_EXTERNA_C_CONV` (texto; a veces varias separadas por coma) |
| `partes_externas`, `n_partes` | agregados de `normalizar_partes` |
| `cod_convenio_marco`, `cod_adenda` | relación con convenio marco / adenda |
| `fecha_publicacion`, `url_publicacion` | publicación en DOGV (URL al PDF) |
| `fichero`, `activo` | nombre del PDF del texto íntegro; `INDICADOR_ACTIVO_CONV == 'S'` |

`normalizar_partes`: `convenio_id, cod_parte, externa, parte_nombre, parte_tipo
(Externa Pública / Privada / Internacional, o tipo de ente GVA), organo_codigo,
importe_parte, obligaciones_economicas_parte, fecha_firma_parte, lugar_firma`.

**No hay NIF de las contrapartes**: el cruce con BORME/BDNS/PLACSP ha de hacerse por nombre
normalizado (muchas contrapartes son públicas: universidades, ayuntamientos, diputaciones).

Volumen 2019–2022: 3.455 convenios (2019: 1.003; 2020: 927; 2021: 800; 2022: 725), 6.656
partes; importe declarado ≈ 946 M€ (2019: 235; 2020: 411; 2021: 203; 2022: 97). Los
datasets 2021 y 2022 se actualizaron por última vez en dic. 2021/2022 (2021 llega a
22/11/2021). **No existen `gob-convenios-2023` y siguientes**: para el periodo de estudio
(jul. 2023–) los convenios solo están en el buscador HTML de GVA Oberta y en el DOGV.

## 3. Registro Oficial de Contratos (`eco-gvo-contratos-AAAA`)

REGCON (`https://hisenda.gva.es/es/web/subsecretaria/contratacion-regcontratos`): contratos
adjudicados por la Generalitat y su sector público inscritos en el registro, incluidos los
**menores** (`CLASE_DE_CONTRATO`: No menor / Menor / Menor 5000). Una fila por contrato x
lote x adjudicatario; 72 columnas (lista completa en los `extras` CKAN). Actualización diaria;
la serie se reescribe por ejercicio (`EJERCICIO` = año de inscripción).

`normalizar_contratos` pasa todas las columnas a snake_case (`CONSELLERIA_ENT_ADJUD`→`organo`,
`NOMBRE_O_RAZON_SOCIAL`→`adjudicatario_nombre`, `EJERCICIO`→`anio`), fechas a `date`
(`aaaa/mm/dd hh:mm:ss.n` y `dd/mm/aaaa`), importes a float, y añade:

- `registro_id` = `{anio}-{NUMERO_DE_REGISTRO}`;
- `adjudicatario_nif` (de `CIF_NIF_ENMASCARADO`): **NIF/CIF del adjudicatario** para personas
  jurídicas; las personas físicas aparecen sin NIF y con nombre "PERSONA FÍSICA ...";
- `url_placsp`: `URL_LICITACION` solo si es URL (filas con URL: 2019–2020 <1 %, 2021 19 %,
  2022–2023 ~55 %, 2024–2026 15–23 %; el resto "No encontrada" / "Pendiente de publicación");
- `fuente` (`eco-gvo-contratos` / `eco-contratos-dana`).

Campos útiles para indicadores: `procedimiento`, `forma_de_adjudicacion`, `num_licitadores`,
`num_empresas_invitadas`, `tipo_tramitacion` (Ordinario / Urgente / **De Emergencia**),
`valor_estimado_sin_iva`, `imp_total_adjud`, `imp_total_final_contrato`,
`tiene_incidencias_mpi` (modificados de plazo/importe), `fecha_publ_licit_perfil`,
`fecha_publ_adj_form_perfil`, `codigo_cpv`, `pyme`, `ute`, `finan_con_fondos_europeos`.

**Cruce con PLACSP** para detectar contratos no publicados: `adjudicatario_nif` +
`expediente` + órgano (`organo`/`unidad`) + importe/fecha de adjudicación; `url_placsp` cuando
existe. Ojo: REGCON incluye menores de < 5.000 € y contratos basados en acuerdos marco
(61–73 % de las filas en 2024–2026, sobre todo Sanidad) que no siempre se publican individualmente en PLACSP.

**Encargos a medios propios NO figuran en REGCON** (no aparecen tipos/procedimientos de
encargo ni VAERSA/TRAGSA como adjudicatarios; VAERSA sí aparece como **órgano adjudicador**).
En PLACSP los encargos aparecen con estado "Encargo formalizado" (ver `ingest/placsp.py`).

### Contratos, lotes y adjudicatarios

La [definición de los campos de REGCON](https://dadesobertes.gva.es/es/dataset/eco-gvo-contratos-2025/resource/eb94c040-e7c0-4793-b921-144d2342d531) distingue el importe de adjudicación del contrato y los importes de cada lote. El [almacén](../../warehouse/build.py) conserva todas las filas por inscripción en `regcon_lotes`. Si una inscripción figura también en el [conjunto de la DANA](https://dadesobertes.gva.es/es/dataset/eco-contratos-dana), prevalecen las filas del general y se conservan la marca y la fecha de emergencia. Las inscripciones que solo figuran en el conjunto DANA conservan sus propios lotes.

- `regcon` y `contratos_regcon` cuentan una sola vez el identificador de registro. Si cambian el expediente, el órgano, el número de lotes o el importe adjudicado entre sus filas, se detiene el cálculo. La fecha es la primera adjudicación válida, en su defecto la primera formalización y, como último recurso, el 1 de enero del año de inscripción.
- `adjudicaciones_regcon` reúne todas las filas de cada NIF en el contrato. Si el desglose está completo y las filas identifican a un único adjudicatario, se atribuye el total de la adjudicación una sola vez.
- Si hay varios, se exige que no falte ningún NIF, que las cuantías de las filas sean no negativas y sumen exactamente el total adjudicado sin IVA, que el importe total de cada lote coincida con su definitivo y que haya tantos conceptos distintos como lotes y filas. Cuando la fuente declara cero lotes se exige una única fila por NIF. El [detalle de la inscripción](https://bbotella.github.io/observatorio-gasto-valenciano/contratos?fuente=gva#reparto-regcon) conserva la suma de las cuantías disponibles y el criterio empleado.
- Si no se acredita el reparto, cada empresa identificada sigue constando en el recuento pero su importe queda vacío. Las tablas públicas solo identifican a personas jurídicas. Los totales por órgano comprenden todos los contratos y no se reconstruyen sumando los importes de fichas de proveedor.

**Corte del 27 de diciembre de 2026.** El cuadro agrupa por año del fichero de inscripción y cubre los ficheros generales. Cada total se calcula con `imp_adjud_sin_iva` una vez por inscripción. Los recuentos por ejercicio de la web usan la fecha de referencia anterior y añaden las inscripciones exclusivas de la DANA.

| Inscripción | Filas | Contratos | No menores | Millones de € sin IVA | Con varias filas | Con varios NIF |
|---|---:|---:|---:|---:|---:|---:|
| 2019 | 29.457 | 28.947 | 3.133 | 1.006,34 | 264 | 0 |
| 2020 | 28.863 | 28.426 | 3.690 | 1.803,23 | 260 | 0 |
| 2021 | 31.065 | 30.593 | 3.435 | 1.713,60 | 237 | 0 |
| 2022 | 34.272 | 33.979 | 3.535 | 2.702,53 | 181 | 0 |
| 2023 | 23.854 | 23.580 | 3.775 | 2.429,53 | 147 | 0 |
| 2024 | 37.432 | 36.805 | 25.081 | 1.531,01 | 190 | 108 |
| 2025 | 67.714 | 66.413 | 53.359 | 2.586,74 | 355 | 239 |
| 2026 | 48.903 | 48.336 | 35.122 | 1.630,14 | 228 | 147 |

Desde 2024 los contratos basados en acuerdo marco se registran uno a uno como «No menor». Hay errores de fecha en origen y adjudicaciones de ejercicios anteriores inscritas después.

El [fichero de 2025](https://dadesobertes.gva.es/es/dataset/eco-gvo-contratos-2025) permite comprobar dos casos. En [2025-19986](https://bbotella.github.io/observatorio-gasto-valenciano/contratos?fuente=gva&anio=2025&registro=2025-19986#reparto-regcon) los 21 lotes de diez NIF suman 58.239.932,20 €. Los dos lotes del NIF B28089225 suman 3.422.765,10 €. En [2025-20020](https://bbotella.github.io/observatorio-gasto-valenciano/contratos?fuente=gva&anio=2025&registro=2025-20020#reparto-regcon) las seis cuantías suman 11.014.768,80 € frente a los 11.014.768,90 € adjudicados. Se conservan las seis participaciones sin imputar importes.

En el periodo del portal, 297.128 contratos tienen fecha de referencia a partir de 2019. Otras 153 inscripciones pertenecen a ejercicios anteriores. De las 1.858 inscripciones publicadas con varias filas, 1.291 tienen un único NIF con cuantía atribuible, 48 permiten un reparto por lotes y 86 por adjudicatario. Las otras 433 se muestran sin atribución individual. Hay 46 inscripciones con varias fechas de adjudicación. El [control de publicación](../../analysis/portal/control.py) comprueba las 2.887 participaciones de personas jurídicas en contratos con varias filas contra sus fichas.

## 4a. REGIA: actividades de influencia (`sec-regia-actividades`)

Cuatro CSV unidos por `id_reunion`: actividades (`tipo`, `asuntos_tratados`, `fecha`,
`huella`), altos cargos asistentes (**solo el cargo**, p. ej. "DG DE TRIBUTOS Y JUEGO", no
el nombre), funcionarios asistentes y grupos de interés (`nombre_gi`, **`num_doc_identidad`
= NIF**, `num_regia`). `normalizar_regia` produce una fila por reunión con `cargos` (lista) y
`grupos` (lista de `{nombre, nif, num_regia}`) → `regia_actividades.jsonl`.
2.614 reuniones (desde 2022). Hay fechas erróneas en origen (p. ej. año 0006).
`sec-regia-grupos` (no descargado) contiene el registro de grupos de interés.

## Uso

```bash
uv run python -m ingest.gva_oberta inventario          # datasets CKAN candidatos
uv run python -m ingest.gva_oberta convenios 2019 2022 # convenios_2019_2022.jsonl + partes
uv run python -m ingest.gva_oberta contratos 2019 2026 # regcon_2019_2026.jsonl (+ DANA)
uv run python -m ingest.gva_oberta regia               # regia_actividades.jsonl
```

Los CSV originales quedan en `data/raw/gva_oberta/<dataset>/`. Al leer los JSONL con polars
usar `pl.read_ndjson(..., infer_schema_length=None)` (columnas mayoritariamente nulas).

## Limitaciones y pendientes

- Convenios 2023– y encargos a medios propios: solo en GVA Oberta HTML, no automatizados
  porque su robots.txt excluye agentes de IA. Revisión manual recomendada de
  `/es/convenios` y `/es/encarrecs-a-mitjans-propis/*` para decidir si un scraper (ejecutado
  por el usuario con el User-Agent genérico del proyecto, que `*` sí permite) es viable.
  Alternativas: DOGV (los convenios se publican con URL en `url_publicacion`) y PLACSP
  ("Encargo formalizado").
- Altos cargos (fichas, retribuciones, declaraciones de bienes, agendas): sin dataset abierto;
  solo HTML/PDF. Los datos personales deben guardarse tal y como se publican, sin enriquecer.
- Convenios: sin NIF de contrapartes; nombres no normalizados (misma universidad con 3–4
  grafías).

## Cruce REGIA → contratos y subvenciones (`analysis/indicadores/lobbies.py`)

- **Almacén:** `warehouse.build --solo regia` crea `regia_reuniones`, `regia_grupos` (NIF del grupo) y `regia_cargos`.
- **Cruce:** cada contrato del Registro Oficial de Contratos, y cada concesión de la BDNS de la Generalitat que no sea de un programa masivo, se asocia a la reunión más reciente del mismo NIF si se adjudicó en los 365 días siguientes. Resultado en `lobby_contratos`, `lobby_subvenciones` y `lobby_resumen`.
- **Marcas para la revisión:**
  - `sin_relacion_previa`: el grupo no tenía ningún contrato o ayuda de la GVA desde 2019 antes de su primera reunión registrada.
  - `no_competitivo`: el contrato es menor, negociado sin publicidad, adjudicación directa o emergencia, o la ayuda es de concesión directa.
- **Primera ejecución (dic. 2026):**
  - 214 grupos tienen contratos posteriores a una reunión: 19.841 contratos y unos 1.124 M€.
  - La mayoría son laboratorios farmacéuticos. Sus negociados sin publicidad suelen deberse a la exclusividad del medicamento (art. 168.a.2º LCSP), así que es contexto, no anomalía.
  - Solo 59 contratos son de grupos sin relación previa. El de mayor importe es una consultoría de 1,8 M€ adjudicada tres meses después de una reunión con la Secretaría Autonómica de Planificación, octubre 2024 → enero 2025.
- **Límites:**
  - El REGIA empieza en 2022.
  - No identifica a los clientes de las consultoras de lobby.
  - Los cargos no se pueden enlazar automáticamente con el órgano de contratación, porque las consellerias se reestructuraron en 2023 y 2024.
  - Una reunión registrada es una actividad legal (Ley 25/2018 de la CV de grupos de interés).

## Marca DANA en el Registro Oficial de Contratos

- El 27 de diciembre de 2026, `eco-contratos-dana` contiene 816 inscripciones. De ellas, 614 coinciden con el registro general y 202 proceden solo de esta fuente. El total sin IVA asciende a 607,27 M€ al contar cada inscripción una vez.
- La columna `dana` de `contratos_regcon` conserva la marca cuando hay solapamiento. Las inscripciones exclusivas se incorporan a la serie general del portal.
- **Uso:** la comparación antes/después incluye la métrica `emergencia_sin_dana`.
- **Resultado:** el aumento de emergencias en la Conselleria de Sanidad (SSCC), de 0 % a 39 %, no es de la DANA.
  - Son 60 contratos de 2024 por 28,5 M€: laboratorio, limpieza, diagnóstico por imagen, alimentación, mantenimiento y sistemas.
  - Corresponden a la reversión a gestión pública de los departamentos de salud de Dénia (enero–febrero de 2024) y Manises (mayo de 2024).
  - Es una emergencia por cambio de modelo de gestión que habrá que contrastar con el art. 120 LCSP. La emergencia exige un acontecimiento catastrófico, una situación de grave peligro o necesidades de defensa nacional; una reversión prevista con antelación encaja mal en ese supuesto.
