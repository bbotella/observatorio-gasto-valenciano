# Sindicatura de Comptes: financiación de partidos y grupos políticos

Módulo: `ingest/sindicatura_partidos.py` · Tests: `tests/test_sindicatura_partidos.py` ·
Fixtures: `tests/fixtures/sindicatura_partidos/` · CLI:
`uv run python -m ingest.sindicatura_partidos` (`--sin-descarga` para re-extraer sin tocar la
red).

PDF en `data/raw/sindicatura_partidos/` (no van a git, unos 210 MB). Tablas en
`data/semillas/sindicatura_partidos/*.jsonl` (sí van a git, unos 750 kB).

Forma parte de la línea de financiación de partidos (`financiacion_partidos.md`, prioridad
alta, punto 1 del orden de trabajo).

## Fuente y descubrimiento

Listado paginado https://www.sindicom.gva.es/va/informes (`?page=N`, unas 10 páginas y 1.900
informes, de 1987 a 2026). El robots.txt de sindicom.gva.es es permisivo. Se usa
`ingest.http`, con caché y User-Agent genérico, y una pausa de 1,5 s entre peticiones.

`descubrir()` recorre todo el listado, y `clasificar()` se queda con tres familias por el
título:

| Tipo (`tipo`) | Qué es | Informes | Años |
|---|---|---|---|
| `contabilidad_electoral` | Fiscalización de la regularidad de las contabilidades electorales de las elecciones a Les Corts (art. 45 de la Ley 1/1987, Electoral Valenciana) | 11, incluida la adenda de 2007 | elecciones de 1987, 1991, 1995, 1999, 2003, 2007, 2011, 2015, 2019 y 2023 |
| `cuentas_corts` | Informe sobre la Cuenta General o las cuentas anuales de Les Corts, que incluye las subvenciones a los grupos parlamentarios y, desde 2022, el control financiero de la Intervención | 11, incluida una corrección de erratas de 2015 | ejercicios 2015 a 2024 |
| `grupos_municipales` | Control de los ayuntamientos de 20.000 a 50.000 habitantes sobre las aportaciones a sus grupos políticos | 1 | ejercicio 2022 (con datos de 2020 a 2022) |

**Total: 23 PDF.** El catálogo, con la URL y el estado de cada uno, está en
`informes.jsonl`. Los estados posibles son `extraido`, `escaneado_sin_texto` y `catalogado`.

**No hay en la Sindicatura:**
- informes sobre las asignaciones a los grupos de las **diputaciones**;
- informes sobre **fundaciones vinculadas a partidos**: los fiscaliza el Tribunal de Cuentas;
- informes de **auditoría propios de cada grupo parlamentario**: la Sindicatura los trata
  dentro del informe de las cuentas de Les Corts.

Las elecciones de 2024 y las locales son competencia del Tribunal de Cuentas. Las
"comptabilitats electorals" del listado son siempre las de Les Corts.

## Tablas extraídas

Todas son JSONL, con una fila por línea. Los importes de 1999 están en **pesetas**
(`moneda: "ESP"`). En `electoral_formaciones`, cada importe tiene además una columna `*_eur`
convertida a 166,386 pesetas por euro.

### Contabilidades electorales

| Fichero | Filas | Grano y campos |
|---|---|---|
| `electoral_formaciones.jsonl` | 36 | Una fila por **elección y formación**. Campos: `votos`, `pct_votos`, `escanos`, `subvencion_escanos`, `subvencion_votos`, `subvencion_maxima`, `anticipo` (acordado por la JECV), `anticipo_neto_cobrado` y `anticipo_gastos_cobro` (en 2023, por el *confirming*), `subvencion_pendiente` (solo en 1999), `gastos_declarados`, `gastos_regulares_justificados`, `gastos_no_electorales`, `gastos_no_justificados`, `gastos_fuera_periodo`, `importe_subvencionable` (con `importe_subvencionable_calculado`), `deudas_entidades_credito`, `ingresos_privados`, `proveedores_umbral`, `proveedores_no_informan`, `propuesta_reduccion` y `excede_limite`. |
| `electoral_cuentas.jsonl` | 755 | Formato largo (`cuadro`, `concepto`, `etiqueta`, `importe`) de los cuadros con una columna por formación. `cuadro` puede ser `desglose` (gastos regulares, no electorales, no justificados y fuera de periodo), `naturaleza` (art. 130 LOREG: sobres y papeletas, prensa y radio, publicidad exterior, alquileres, personal, intereses…), o `balance` y `resultados` (solo 2023). |
| `electoral_limites.jsonl` | 15 | Límite de gasto por circunscripción (Alacant, Castelló y València) y elección. |
| `electoral_entidades.jsonl` | 57 | **Entidades financieras** citadas en los recursos declarados (préstamos y pólizas, con el importe de la frase) y **proveedores** que el informe lista con nombre e importe, en general los que no comunicaron su facturación a la Sindicatura (art. 133 LOREG). Solo personas jurídicas. |
| `electoral_incidencias.jsonl` | 102 | Frases de los apartados de cada formación que describen una incidencia: presentación fuera de plazo, gastos no electorales o no justificados, pendientes de pago, proveedores o bancos que no informan, contabilización incorrecta, límites excedidos, aportaciones sin identificar… Incluye el subapartado de origen. |

Notas de campo:
- `importe_subvencionable_calculado = true`: el informe no trae la columna "import
  subvencionable" (1999 y 2007) y se calcula como `min(subvencion_maxima,
  gastos_regulares_justificados)` (art. 127.1 LOREG). En 1999 y 2007 la Sindicatura
  publica ese mismo cálculo como "import màxim".
- `deudas_entidades_credito`: suma del pasivo no corriente y corriente del balance electoral.
  Solo existe en 2023; antes, el crédito aparece en `electoral_entidades`.
- `propuesta_reduccion`:
  - `false` si la conclusión dice "resol no formular cap de les propostes";
  - `null` si no hay apartado de conclusión.

  **La Sindicatura no ha propuesto nunca reducir la subvención** (1999 a 2023).
- `excede_limite`: alguna frase dice que la formación "ha excedit/superat el límit". Puede ser
  el límite general o los sectoriales de publicidad (arts. 55 y 58 LOREG). El caso detectado
  es el del PP en 2007: superó en 6.769 € el límite de publicidad exterior.
- `proveedores_umbral` y `proveedores_no_informan`: número de proveedores por encima del umbral
  (6.010,12 € o 10.000 €) y número de los que no informaron, según el texto ("Huit dels
  tretze proveïdors…").

### Grupos parlamentarios de Les Corts

| Fichero | Filas | Grano y campos |
|---|---|---|
| `grupos_parlamentarios.jsonl` | 357 | Formato largo (`ejercicio`, `grupo`, `concepto`, `importe` o `valor_texto`, `cuadro`, `tramo`, `pagina`) de los cuadros por grupo. |
| `grupos_parlamentarios_resumen.jsonl` | 40 | Una fila por **grupo y ejercicio**, de 2018 a 2024. Campos: `subvencion_total`, `subvencion_justificada`, `subvencion_no_justificada`, `reintegros`, `total_a_reintegrar`, `aportacion_partido_cuentas`, `fecha_entrega_cuentas` y `n_incidencias`. |
| `grupos_parlamentarios_incidencias.jsonl` | 143 | Frases de las secciones sobre subvenciones a grupos que describen una incidencia: cuentas fuera de plazo, gastos sin justificar, reintegros, excedentes no devueltos, NIF o cuenta bancaria del partido, aportaciones al partido sin convenio… `grupo = "TODOS"` cuando la frase no nombra a ningún grupo. |

Cuadros que se reconocen (`concepto`):

| Ejercicio | Cuadro | Conceptos |
|---|---|---|
| 2018 y 2020 | Memoria de Les Corts | asignación, aparcamiento, asistentes, total y reintegros |
| 2019 | Quadre 2 | fija, variable por diputados, variable por asistentes, aparcamiento, total y reintegros |
| 2019 a 2021 | Fechas de entrega de las cuentas | fechas |
| 2022 | Quadre 2, control financiero de la Intervención | concedida, justificada, no justificada, otros reintegros y total a reintegrar |
| 2022 a 2024 | Aportaciones de los grupos a sus partidos | según las cuentas y según los convenios de la X y la XI legislatura |
| 2022 y 2023 | Memoria de Les Corts | por legislatura: en 2023, un tramo para la X y otro para la XI, que el resumen suma |
| 2023 | Presentación de cuentas | anuales, certificados y trimestrales |
| 2024 | Cuenta 441 y subvenciones de 2023 a reintegrar | saldos, cobros, bajas y altas |

Siglas de los grupos:
- `PP`, `PSOE`, `COMPROMIS`, `CS`, `VOX`;
- `UNIDES_PODEM`, que agrupa Podemos-Podem (IX legislatura) y Unides Podem (X);
- `NO_ADSCRITS`.

### Grupos políticos municipales (2022)

| Fichero | Filas | Grano y campos |
|---|---|---|
| `grupos_municipales.jsonl` | 482 | Formato largo por **ayuntamiento, ejercicio y concepto**. Conceptos: `dotacion` (2020-2022), `reintegro` (2020-2022), `componente_fijo`, `componente_variable`, `asignacion_teorica`, `pct_fijo`, `pct_variable`, `concejales_con_dotacion`, `dotacion_total` y `dotacion_por_concejal`. Apéndices 4 a 7, con 41 ayuntamientos. |
| `grupos_municipales_control.jsonl` | 40 | Una fila por ayuntamiento con dotación (apéndice 1). Campos: `dotacion_global` y los indicadores `exige_nif_propio`, `pleno_recibe_contabilidad`, `control_intervencion`, `publica_bdns` y `publica_transparencia` (este último del apéndice 8). |

Los indicadores son `true`, `false` o `null`, según la primera frase de la sección del
ayuntamiento que trata cada tema. Por ejemplo, "Tampoc s'han sotmés al control de la
Intervenció municipal…" da `control_intervencion = false`. Recuento actual:

| Indicador | `false` | `null` | Total |
|---|---|---|---|
| `control_intervencion` | 26 | 6 | 40 |
| `pleno_recibe_contabilidad` | 29 | 6 | 40 |
| `exige_nif_propio` | 5 | 7 | 40 |
| `publica_bdns` | 21 | 1 | 40 |

Estos indicadores encajan con el indicador 3 de `financiacion_partidos.md`, sobre las
asignaciones a grupos municipales.

## Cómo se extrae

Se usa `pdftotext -layout` (poppler), con el mismo ayudante que `sindicatura_control.py`.
Se quitan las cabeceras repetidas y los números de página.

**Cuadros con una fila por formación** (votos, subvención máxima, anticipos, declaración de
gastos regulares e importe subvencionable):
- Se agrupan las filas consecutivas que empiezan por el nombre de una formación (`formacion()`
  lo normaliza a sigla).
- Cada cuadro se clasifica por el texto anterior ("Per escons", "Acompte/Bestreta", "regulars")
  y por la posición de las palabras clave de la cabecera.
- Los nombres partidos en dos líneas se recomponen. Ejemplo de 2007: "Esquerra Unida-Bloc-…" en
  una línea, los votos en la siguiente y "Compromís pel País Valencià 8,02%" en la tercera.

**Cuadros con una columna por formación** (desglose, naturaleza, balance y resultados):
- Se localiza la línea de cabecera con las siglas, incluidas las partidas en varias líneas como
  "Unides / Podem - EU".
- Los importes se asignan por orden. Con importe y porcentaje (el doble de valores) se toman
  uno de cada dos; si faltan valores, se asignan por el borde derecho más cercano.

**Apartados de texto por formación** ("2.2 Partit Popular (PP)", "1. PARTIT POPULAR (PP)"):
- Se separan los subapartados: información presentada, recursos, gastos, terceros y conclusión.
- De ellos salen los bancos, los proveedores, las incidencias y la propuesta de reducción.
- En 2003 los cuadros son imágenes y de este apartado sale también el gasto regular
  justificado ("s'eleven a 988.639 euros").

**Grupos parlamentarios:**
- Se buscan las filas que empiezan por un grupo ("Socialista", "Grupo Parlamentario Popular"…).
- El cuadro se identifica por el título más cercano (`_CUADROS_GRUPOS`).
- Si un grupo se repite dentro del mismo cuadro, empieza un segundo periodo (`tramo`).

## Privacidad

Las semillas van a git, así que **no se guardan nombres de personas físicas**:
- Los proveedores sin forma jurídica (S.A., S.L.…) solo se guardan si:
  - tienen una palabra de empresa (Grupo, Media, Publicidad, Gráficas…);
  - o son una sola palabra (marca: Sundisa, Meydis).

  Se descartan los que empiezan por un nombre de pila. En 1999 se descarta así "Marc Martí".
- Las frases de incidencias y los contextos pasan por `anonimiza()`, que cambia "senyor/senyora/
  Sr./Sra. Nombre Apellidos" por `[persona]`.
- No se procesan:
  - la adenda de 2007, que cita a una directora general;
  - las alegaciones de los anexos, firmadas por personas: el texto de los grupos se corta en
    "TRÀMIT D'AL·LEGACIONS".
- Los informes no dan los nombres de los administradores electorales: hablan de
  "l'administradora general de VOX".

## Limitaciones

- **1987, 1991 y 1995**: PDF escaneados sin capa de texto (no hay OCR). Solo se catalogan.
- **2003**: los cuadros 1 a 6 son imágenes ("+++ quadre 1, pàg. 9 +++"). Solo hay gasto
  regular justificado, bancos, proveedores e incidencias del texto. No hay votos, subvención
  máxima ni anticipos.
- **Los proveedores con nombre** solo aparecen en 1999, 2003 y 2007, y solo los que **no
  informaron** a la Sindicatura. Ejemplo: Orange Market, S.L., 175.000 € del PP en 2007.
  Desde 2011 los informes solo dan recuentos ("Huit dels tretze proveïdors…"). Para cruzar
  proveedores de campaña con contratistas hay que ir al Tribunal de Cuentas (art. 133 LOREG).
- **Las entidades financieras** solo aparecen con nombre hasta 2019. En 2023 son "una entitat
  financera". La deuda bancaria de 2023 sale del balance (`deudas_entidades_credito`).
  `importe` en `electoral_entidades` es la primera cifra de la frase: puede ser el límite de
  la póliza, el principal o los intereses. Revisar `contexto`.
- **Límite de gasto por formación**: solo se fiscaliza el de las formaciones que no concurren
  a la vez a otras elecciones. En 2019 y 2023 el límite conjunto con generales o locales lo
  verifica el Tribunal de Cuentas.
- **Grupos parlamentarios**:
  - no hay importes por grupo en 2015 a 2017, porque los informes solo comentan la
    normativa;
  - en 2021 y 2024 el informe no reproduce el cuadro de la memoria;
  - la memoria de 2020 y la de 2023 vienen de un escaneo con OCR, y `num()` corrige errores
    del tipo "309.166.37";
  - en 2022 el resumen usa el cuadro del control financiero, y la memoria queda en el
    fichero largo;
  - el "remanente" no viene en cuadros: los excedentes o resultados positivos de cada grupo
    están en las frases de `grupos_parlamentarios_incidencias` ("resultats positius per
    3.045 euros…") y los reintegros, en `total_a_reintegrar`.
- **Grupos municipales**:
  - solo hay un informe, de los municipios de 20.000 a 50.000 habitantes en 2022;
  - los indicadores de control salen de frases con redacción variable: hay `null` y conviene
    revisarlos contra el PDF antes de publicarlos.
- **Incidencias**: se eligen por palabras clave ("incompl", "no justificad", "fora del
  termini", "reintegr"…). Hay algún falso positivo (frases descriptivas) y puede faltar
  alguna incidencia redactada de otra forma.
- Los nombres de formación siguen el informe y las siglas son una normalización propia:
  - `COMPROMIS` agrupa Compromís pel País Valencià (2007), Bloc-Iniciativa-Verds (2011) y
    Coalició Compromís;
  - `UP-EUPV` es la coalición de 2019 y 2023;
  - `PODEM` es Podemos en 2015.
