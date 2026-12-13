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
| `electoral_formaciones.jsonl` | 35 | Una fila por **elección y formación**. Campos: `votos`, `pct_votos`, `escanos`, `subvencion_escanos`, `subvencion_votos`, `subvencion_maxima`, `anticipo` (acordado por la JECV), `anticipo_neto_cobrado` y `anticipo_gastos_cobro` (en 2023, por el *confirming*), `subvencion_pendiente` (solo en 1999), `gastos_declarados`, `gastos_regulares_justificados`, `gastos_no_electorales`, `gastos_no_justificados`, `gastos_fuera_periodo`, `importe_subvencionable` (con `importe_subvencionable_calculado`), `deudas_entidades_credito`, `ingresos_privados`, `proveedores_umbral`, `proveedores_no_informan`, `propuesta_reduccion` y `excede_limite`. |
| `electoral_cuentas.jsonl` | 755 | Formato largo (`cuadro`, `concepto`, `etiqueta`, `importe`) de los cuadros con una columna por formación. `cuadro` puede ser `desglose` (gastos regulares, no electorales, no justificados y fuera de periodo), `naturaleza` (art. 130 LOREG: sobres y papeletas, prensa y radio, publicidad exterior, alquileres, personal, intereses…), o `balance` y `resultados` (solo 2023). |
| `electoral_limites.jsonl` | 15 | Límite de gasto por circunscripción (Alacant, Castelló y València) y elección. |
| `electoral_entidades.jsonl` | 57 | **Entidades financieras** citadas en los recursos declarados (préstamos y pólizas, con el importe de la frase) y **proveedores** que el informe lista con nombre e importe, en general los que no comunicaron su facturación a la Sindicatura (art. 133 LOREG). Solo personas jurídicas. |
| `electoral_incidencias.jsonl` | 138 | Frases de los apartados de cada formación que describen una incidencia: presentación fuera de plazo, gastos no electorales o no justificados, pendientes de pago, proveedores o bancos que no informan, contabilización incorrecta, límites excedidos, aportaciones sin identificar… Incluye el subapartado de origen (`apartado`) y los campos de la verificación manual: `verificado`, `es_incidencia`, `gravedad` (`salvedad`, `observacion` o `neutra`) y `nota`. |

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
| `grupos_parlamentarios_resumen.jsonl` | 40 | Una fila por **grupo y ejercicio**, de 2018 a 2024. Campos: `subvencion_total`, `subvencion_justificada`, `subvencion_no_justificada`, `reintegros`, `total_a_reintegrar`, `aportacion_partido_cuentas`, `fecha_entrega_cuentas` y `n_incidencias` (solo las frases con `es_incidencia` verdadero). |
| `grupos_parlamentarios_incidencias.jsonl` | 156 | Frases de las secciones sobre subvenciones a grupos que describen una incidencia: cuentas fuera de plazo, gastos sin justificar, reintegros, excedentes no devueltos, NIF o cuenta bancaria del partido, aportaciones al partido sin convenio… `grupo = "TODOS"` cuando la frase no nombra a ningún grupo o afecta a todos. `ejercicio` es el de las subvenciones de las que habla la frase (el informe de 2024 comenta las de 2022 y 2023). Mismos campos de verificación que `electoral_incidencias`. |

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
| `grupos_municipales_control.jsonl` | 40 | Una fila por ayuntamiento con dotación (apéndice 1). Campos: `dotacion_global`, los indicadores `exige_nif_propio`, `pleno_recibe_contabilidad`, `control_intervencion`, `publica_bdns` y `publica_transparencia` (este último del apéndice 8), `verificado` y, si se corrigió a mano, `nota_verificacion`. |

Los indicadores son `true` o `false` según las frases de la sección del ayuntamiento que
tratan cada tema (`_tres_estados`, `_si_no`, `_control_intervencion`). Por ejemplo,
"Tampoc s'han sotmés al control de la Intervenció municipal…" da
`control_intervencion = false`, salvo que otra frase diga "sí que s'han sotmés…". `null`
queda reservado para cuando el informe no dice nada (no ocurre en 2022). Recuento tras la
verificación manual, que coincide con las notas resumen 13, 17, 18 y 21 del informe:

| Indicador | `true` | `false` |
|---|---|---|
| `exige_nif_propio` | 34 | 6 |
| `pleno_recibe_contabilidad` | 10 | 30 |
| `control_intervencion` | 14 | 26 |
| `publica_bdns` | 16 | 24 |
| `publica_transparencia` | 25 | 15 |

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
  - los indicadores de control salen de frases con redacción variable; están revisados contra
    el PDF (ver abajo) y tres valores se corrigen a mano por contradicciones del informe.
- **Incidencias**: se eligen por palabras clave ("incompl", "no justificad", "fora del
  termini", "reintegr"…) y se han revisado una a una contra los PDF (ver abajo). Las frases
  descriptivas se conservan con `es_incidencia = false` y `gravedad = "neutra"`. Puede faltar
  alguna incidencia redactada de otra forma.
- Los nombres de formación siguen el informe y las siglas son una normalización propia:
  - `COMPROMIS` agrupa Compromís pel País Valencià (2007), Bloc-Iniciativa-Verds (2011) y
    Coalició Compromís;
  - `UP-EUPV` es la coalición de 2019 y 2023;
  - `PODEM` es Podemos en 2015.

## Verificación manual (diciembre de 2026)

Se revisaron contra los PDF originales todas las frases de incidencias, los 40 ayuntamientos
del control municipal y las cifras clave de 2019 y 2023. El resultado queda en las semillas de
dos formas:
- **Errores sistemáticos**: corregidos en el parser (lista de abajo).
- **Clasificación y fallos puntuales**: en `data/semillas/sindicatura_partidos/correcciones.json`,
  que `aplica_correcciones()` carga al final de `extraer()`. Cada frase se identifica por año,
  formación o grupo y el comienzo del texto (`texto_inicio`, 100 caracteres). Una frase que
  no está en el fichero sale con `verificado = false` y la clasificación vacía. Si el parser
  cambia y aparece una frase nueva, hay que revisarla y añadirla al fichero.

Criterio de `gravedad`:
- `salvedad`: incumplimiento atribuible a la formación o al grupo con efecto económico o legal:
  gastos excluidos de la subvención, cuentas fuera de plazo, aportaciones sin identificar
  (art. 126 LOREG), exceso de límite, excedentes no reintegrados, NIF o cuenta del partido,
  aportaciones al partido sin convenio o sin justificar.
- `observacion`: deficiencia formal o contable sin efecto directo (contabilidad no separada
  por provincias, acta de arqueo, clasificación de gastos, contabilización de la subvención),
  o incumplimiento de un tercero (proveedores o bancos que no informan a la Sindicatura).
- `neutra`: descripción, dato (gastos pendientes de pago a la fecha de presentación), norma o
  método, o frase que dice que todo es correcto. `es_incidencia = false`.

### Contabilidades electorales (`electoral_incidencias`)

**Las 102 frases extraídas por palabras clave:**
- 69 contenían una incidencia real:
  - 4 eran fragmentos sueltos ("En conseqüència, aquestes despeses no s'han considerat…") que
    habían perdido la frase anterior, la del importe;
  - 7 llevaban pegado el punto siguiente de la enumeración (`b)`, `c)`, `d)`) o la frase
    siguiente tras una sigla ("LOREG. Sobre…").
- 33 eran neutras (32 %):
  - 28 eran datos descriptivos: 27 de gastos pendientes de pago y 1 sobre el *confirming*;
  - 4 decían "no ha excedit el límit";
  - 1 decía "que és correcte".
- Formación y apartado: 0 errores. Los apartados de cada formación se delimitan bien en todos
  los años.

**Faltaban incidencias.** El caso más claro es la falta de "no" en "no corresponen a despeses
relacionades amb les eleccions", que dejaba fuera los gastos excluidos de Cs, Vox y UP-EUPV en
2019. También faltaban:
- las presentaciones con retraso: EUPV y BNV en 1999, Cs en 2015 y Cs en 2019;
- los gastos "no degudament justificats" o "no considerats com a tals" de 1999 y 2003;
- las aportaciones sin identificar de EUPV y UV en 1999 y del Bloc en 2003;
- los bancos que no informan en 2003;
- los errores y ajustes contables de 2019 y 2023.

**Tabla final:** 138 frases, todas verificadas.

| `gravedad` | Frases |
|---|---|
| `salvedad` | 29 |
| `observacion` | 79 (26 son la excepción formal recurrente de contabilidad única para toda la Comunitat, y 24 son incumplimientos de terceros) |
| `neutra` | 30 |

### Grupos parlamentarios (`grupos_parlamentarios_incidencias`)

**Las 143 frases originales:**
- 98 incidencias reales (69 %) y 37 neutras: normas, acuerdos de la Mesa, citas, reintegros ya
  hechos y grupos citados como cumplidores o como excepción ("Només dos grups, Vox i
  Compromís, han observat els terminis").
- **Grupo erróneo en 12 filas:**
  - 8 venían de frases pegadas por la viñeta U+F0B7 (fuente Symbol) de los informes de 2019 y
    2021, que el parser no reconocía. Por ejemplo, "comparteix el seu NIF amb el PSPV-PSOE"
    salía asignada a PP, Cs, Compromís, Unides Podem y Vox;
  - "socialista" en minúscula;
  - "aquest grup" sin nombre.
- **Ejercicio erróneo en 5 filas:** el informe de 2024 sobre los reintegros de las subvenciones
  de 2023.

**Tabla final:** 156 frases, todas verificadas.

| `gravedad` | Frases |
|---|---|
| `salvedad` | 62 |
| `observacion` | 60 |
| `neutra` | 34 |

Además:
- se eliminan 3 frases que solo citaban al grupo como excepción;
- 1 frase pasa a otro grupo con `grupo_correcto` ("aquest grup" en 2022). Los demás errores
  de grupo y de ejercicio ya los corrige el parser;
- 3 frases del tipo "Cap grup, excepte Vox, ha aportat la fitxa de tercers" pasan a `TODOS`;
- 1 frase cambia de ejercicio con `ejercicio_correcto`.

### Grupos municipales (`grupos_municipales_control`, `grupos_municipales`)

**Aciertos del fichero original por campo, sobre 40:**

| Campo | Aciertos |
|---|---|
| `dotacion_global` | 40 |
| `exige_nif_propio` | 17 |
| `pleno_recibe_contabilidad` | 6 |
| `control_intervencion` | 15 |
| `publica_bdns` | 34 |
| `publica_transparencia` | 39 |

**Causa principal:** `lineas()` borraba como "cabecera repetida" cualquier línea presente en 15
páginas o más. En el apéndice 1, las frases de plantilla se repiten literalmente en cada
ayuntamiento ("El Ple de la corporació no ha sol·licitat…", "Tampoc s'han sotmés al control
de la Intervenció…"). Al borrarlas se vaciaba el apartado 4 de muchos ayuntamientos, y de ahí
salían los `null` y los falsos `true`.

**Estado actual:**
- Las cabeceras solo se buscan en las 4 primeras y las 3 últimas líneas de cada página. Ninguna
  otra tabla de la fuente cambia con esto.
- Se han ampliado las redacciones que reconoce cada indicador.
- Todos los campos coinciden con el PDF y con las notas resumen. Tres se corrigen a mano por
  contradicciones del propio informe:
  - **Calp, `exige_nif_propio = false`**: el acuerdo de Pleno lo prevé, pero la nota 13 dice
    que no se exigió en el mandato 2019-2023.
  - **Onda, `publica_transparencia = true`**: el apéndice 8 la marca como "No publiquen", pero
    su apartado y la nota 18 dicen que publica.
  - **la Vila Joiosa, `publica_bdns = false`**: su apartado dice que publica en la BDNS, pero
    no figura entre los 16 de la nota 21. Se sigue la nota.

`grupos_municipales`: se compararon los 482 valores de los apéndices 4 a 7 (41 ayuntamientos)
y no hay ninguna discrepancia.

### Cifras clave de 2019 y 2023

**Comprobado contra los cuadros del PDF:**
- `electoral_formaciones`: votos, escaños, subvención máxima (por escaños y por votos),
  anticipos, gastos declarados, gastos regulares justificados, gastos excluidos e importe
  subvencionable de las formaciones de 2019 y 2023;
- `grupos_parlamentarios_resumen`:
  - 2019: subvención total y reintegros (cuadro 2);
  - 2023: subvención total como suma de la X y la XI legislatura (memoria de Les Corts) y
    total a reintegrar (cuadro 3 del informe de 2024).

Todas las cifras coinciden, con dos excepciones:
- **2019, anticipo de Podem (108.971 €):** el cuadro 4 lo da a nombre de Podem, por sus
  resultados de 2015, y salía como una fila `PODEM` suelta. Se pasa a `UP-EUPV`, la coalición
  de 2019; su apartado del informe dice que ese anticipo estaba pendiente de cobro.
- **2023, gastos declarados de Cs:** el texto del apartado 6.3 dice 170.219 €, pero los cuadros
  1, 2 y 3, el balance y la cuenta de resultados dicen 170.129 €. La semilla se queda con
  170.129 € y lo anota en `nota_verificacion`.

### Cambios en el parser

- `frases()`:
  - parte las enumeraciones `a) … b) …`;
  - corta tras siglas ("LOREG. Sobre") y formas jurídicas ("S.L. Pel");
  - reconoce la viñeta U+F0B7;
  - quita el número de la lista siguiente que queda pegado al final ("… de 2023. 3.").
- `frases_unidas()`: une a la frase anterior las que empiezan por "En conseqüència" o "Per
  tant".
- `_INCIDENCIA_RE` y `_NO_INCIDENCIA_RE`: nuevas palabras clave (retraso, gastos no
  considerados o mal justificados, art. 126, errores y ajustes contables, bancos que no
  informan…) y nuevas exclusiones ("no ha excedit", "que és correcte").
- `incidencias_grupos()`:
  - `grupo()` acepta minúsculas;
  - las viñetas "Grup parlamentari X." dan grupo a las frases siguientes ("aquest grup");
  - el ejercicio se toma de "subvencions de l'exercici AAAA" cuando la frase habla de otro
    año;
  - nuevas palabras clave: fichas de terceros, "excepte", "no coincideix", "no ha subscrit
    conveni"…
- `lineas()`: solo busca las cabeceras repetidas en los bordes de la página.
- Indicadores municipales: nuevos patrones de tema y de negación. La negación se busca antes de
  "encara que" o "si bé", y se ignoran las recomendaciones de plantilla.

Tests en `tests/test_sindicatura_partidos.py`. Entre otras cosas, comprueban que todas las
frases de las semillas están verificadas y que los indicadores municipales suman lo mismo que
las notas del informe.

