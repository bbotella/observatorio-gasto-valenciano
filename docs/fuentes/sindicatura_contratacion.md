# Sindicatura de Comptes: contratos señalados en los informes de fiscalización

Módulo: `ingest/sindicatura_contratacion.py` · Tests: `tests/test_sindicatura_contratacion.py` ·
Fixtures: `tests/fixtures/sindicatura_contratacion/` · CLI:
`uv run python -m ingest.sindicatura_contratacion` (`--sin-descarga` para re-extraer sin
tocar la red, `--solo-descarga` para no extraer).

## Corte del 27 de diciembre de 2026

[Explorar la muestra y los descartes](https://bbotella.github.io/observatorio-gasto-valenciano/contraste) · [Documentos verificados](../../data/semillas/sindicatura/verificacion.json) · [Criterios de emparejamiento](../../analysis/validacion_contratos.py)

Se revisaron 104 informes de contratación y seis de control interno. Los 58 informes con tablas extraíbles reúnen 873 filas. De ellas, 808 pertenecen a la muestra fiscalizada, 589 tienen código de expediente y 479 tienen al menos un párrafo de incidencia asociado. Los tres recuentos se solapan. Los valores del apartado del 11 de diciembre describen la versión anterior.

El [informe de contratación de la Administración de la Generalitat de 2025](https://www.sindicom.gva.es/public/Attachment/2026/12/informe_auditoria_compliment_legalitat_contractacio_administracio_gva_2025_val_signat.pdf) aporta 41 filas en las páginas 33 a 36. Los cuadros identifican contratos por número de orden. Los números 8, 9, 10 y 11 aparecen además junto a códigos explícitos en las páginas 110 y 113. Se conserva por separado la página del código. Las alegaciones se utilizan exclusivamente para identificar la referencia.

### Qué llega al contraste estadístico

- Solo se admiten filas de muestra con expediente y un órgano identificado. Las [equivalencias revisadas](../../data/semillas/sindicatura/organos.csv) y las [secciones de informes colectivos](../../data/semillas/sindicatura/secciones.csv) delimitan el órgano admisible. Para estas últimas se exige también la huella del PDF.
- El cruce normaliza separadores y excluye sufijos de lote. Exige órgano compatible, año de referencia a una distancia máxima de un ejercicio y una única relación en ambos sentidos. La puntuación y la existencia de incidencias quedan fuera de la decisión.
- Se muestran los descartes y los resultados de la prueba exacta de Fisher. Se corrigen las comparaciones múltiples dentro de cada familia. La publicación comprueba que la muestra, las pruebas y los modelos se refieren a los mismos expedientes.
- La [semilla de validación](../../data/semillas/sindicatura/incidencias_contratacion.jsonl) contiene únicamente los campos necesarios para identificar la fuente, la referencia y el resultado. Los PDF y los textos extraídos permanecen fuera del repositorio.

## Para qué

Las etiquetas por municipio (control interno: ACO/OFP, ver `sindicatura.md`) no sirven para
validar los indicadores de riesgo de los contratos. Aquí se construyen **etiquetas por
contrato**: los contratos que la Sindicatura de Comptes revisó en sus informes de
fiscalización, con las incidencias que el informe les atribuye. Los contratos revisados en los
que no se ha asignado ninguna incidencia se conservan como **negativos** (con reservas, ver
"Limitaciones").

## Fuente y descubrimiento

Listado paginado https://www.sindicom.gva.es/va/informes (`?page=N`, ~100 informes por
página, del más reciente al más antiguo). Cada fila tiene año, título, volumen (en la Cuenta
General) y un enlace `/public/Attachment/AAAA/M/fichero.pdf`. El `id` de la fila
(`js-fila-informe<marca>`) empieza por la marca de tiempo Unix de alta del informe, que coincide
con la carpeta `AAAA/M` del PDF: se usa como **fecha de publicación** (si no cuadra, se usa el
mes de la carpeta).

`descubrir()` recorre el listado (pausa de 1,5 s entre peticiones, User-Agent genérico de
`ingest.http`) hasta llegar a informes anteriores a 2019. `clasificar()` se queda con los de
**ejercicio fiscalizado ≥ 2019** que revisan contratos:

| Tipo (`tipo`) | Qué es | Informes | Ejercicios |
|---|---|---|---|
| `contratacion_general` | Auditoría de la contratación de l'Administració de la Generalitat (anual) y fiscalización de la contratación de las entidades locales | 9 | 2019-2024 |
| `contratacion_dana` | Informe especial de la contratación DANA 2024-2025 en el sector autonómico | 1 | 2024-2025 |
| `contratacion_entidad` | Auditorías de contratación de entidades concretas (CHGUV, Consorci Hospitalari Provincial de Castelló, EPSAR, FGV, VAERSA, ATMV, Espais Econòmics, SGISE, AUMSA, fundaciones de investigación sanitaria, LABORA-DANA...) | 18 | 2020-2025 |
| `diversos_aspectos` | "Fiscalització de diversos aspectes de la gestió" de ayuntamientos (y EMSHI, Aguas de Alicante), que suelen incluir una muestra de contratos | 25 | 2019-2025 |
| `entidad` | Fiscalizaciones de entidades del sector público (ATV, ATMV, ISTEC, Turisme, IVF, EVHA, CVMC, SAMC, universidades...) | 22 | 2019-2023 |
| `sector_instrumental` | Volúmenes II-V de la Cuenta General (organismos autónomos, sociedades, fundaciones, consorcios) | 24 | 2019-2024 |

Total: **99 informes** (publicados entre 2020-03 y 2026-11), ~1 GB de PDF. Se excluyen por
título los de control interno, entorno de control, ciberseguridad, subvenciones, personal,
cuentas anuales, Cuenta General de entidades locales, auditorías operativas, etc. Los informes
de "informació contractual del sector públic local" (ejercicios 2017-2019) se excluyen porque
solo tratan de la remisión de información, no de contratos concretos.

**El sitio no responde desde los runners de GitHub Actions**: el módulo solo funciona en local
y no forma parte del pipeline automático.

## Salidas (`data/raw/sindicatura/contratacion/`, no versionado)

- Los PDF (nombre original). La descarga es reanudable: no se vuelve a bajar un PDF existente.
- `informes.jsonl`: `titulo`, `tipo`, `entidad` (auditada, heurística a partir del título),
  `ejercicio` (último ejercicio fiscalizado), `ejercicios`, `url`, `fecha_publicacion`,
  `volumen`, `fichero`.
- `incidencias.jsonl`: **una fila por (informe, contrato)**:

| Campo | Contenido |
|---|---|
| `informe`, `titulo_informe`, `tipo_informe`, `entidad`, `ejercicio`, `url` | del informe |
| `num` | número de orden en la muestra (los informes de la Generalitat solo identifican así los contratos) |
| `expediente` | código tal como aparece en la tabla o en el texto (`CMAYOR/2025/HGUV0/0243`, `PAS 14/2024 (5 lots)`, `58207/2023`...) |
| `objeto`, `importe` (euros; las tablas en millones se convierten), `importe_texto`, `procedimiento`, `tipo_contrato`, `organo` (conselleria/entidad si la tabla la da) | de la tabla de la muestra |
| `adjudicatario` | solo si la tabla tiene columna de adjudicatario/tercero **y** el nombre tiene forma jurídica (SA, SL, UTE, Cooperativa, Fundació...). Nunca personas físicas |
| `en_muestra` | `true` si el contrato sale de una tabla de la muestra; `false` si solo aparece en el texto (cabecera "Expedient X, “...”" con incidencias) |
| `tabla`, `pagina_tabla` | título y página de la tabla |
| `con_incidencia` | si se le ha asignado algún párrafo de incidencia |
| `tipo_incidencia` | lista de categorías (ver abajo) o `null` |
| `texto` | extracto (≤ 500 caracteres) del primer párrafo de incidencia, con DNI/NIE y "Sr./Sra. Nombre" anonimizados |
| `pagina`, `paginas_incidencia`, `n_parrafos` | página del extracto (o de la tabla en los negativos), páginas y número de párrafos asignados |
| `via` | cómo se asignaron los párrafos: `codigo`, `numero`, `cabecera`, `todos` |
| `sin_incidencias_explicito` | el informe dice expresamente que en ese contrato "no s'han observat (altres) incidències" |

## Cómo se extrae

1. `pdftotext -layout` (poppler). Se quitan la cabecera repetida de cada página y los números
   de página (`lineas`). Se corta el informe en el trámite de alegaciones (los anexos de
   alegaciones e informe sobre alegaciones no se leen).
2. **Tablas de la muestra** (`tablas`): rótulo "Quadre N." con "mostra / revisats /
   seleccionats / fiscalitzats / analitzats" y "contractes / expedients"; cabecera reconocida
   por vocabulario; debe tener una columna identificadora (Núm., Expedient, Codi,
   Referència...). Las columnas se delimitan a medio camino entre las cabeceras (que suelen ir
   centradas) y se corrigen con el inicio más frecuente de las celdas de cada columna. Las
   celdas de varias líneas se agrupan alrededor de la línea con identificador según la
   alineación de la tabla (arriba, abajo o centrada). La tabla termina en "Font", "Total", otro
   "Quadre", un título de apartado, un apartado "a)" o un párrafo.
3. **Párrafos de incidencias** (`extraer`): cada párrafo (o viñeta) se clasifica frase a frase
   (`categorias`): una categoría solo cuenta si su patrón aparece en una frase con una marca de
   incumplimiento ("no consta", "s'incompleix", "no s'ha justificat", "hauria", "retard"...),
   salvo patrones que ya son irregularidad por sí mismos (fraccionamiento, contrato puente,
   enriquecimiento injusto). Después se asigna a contratos:
   - `codigo`: el párrafo cita el código de expediente de un contrato de la tabla (se ignoran
     ceros a la izquierda; "PAS 14/2024" se normaliza a `pas14/2024`);
   - `numero`: "expedients 4, 5 i 9", "contractes 13, 14...", "número 5 de la Conselleria
     de...", resuelto contra la tabla numerada más próxima;
   - `cabecera`: el párrafo está bajo una cabecera "Expedient 7, “...”", "c) Contracte
     44/2023." o bajo un título de apartado que cita contratos ("... (expedient 40)"), hasta el
     siguiente apartado;
   - `todos`: "en tots els expedients...", "en cap expedient consta..." al principio del
     párrafo, aplicado a la última tabla (si está a menos de 400 líneas).

## Categorías (`tipo_incidencia`)

| Categoría | Patrones (val./cas.) |
|---|---|
| `fraccionamiento` | fraccionament, fragmentació, unitat funcional, eludir llindars |
| `necesidad_no_justificada` | justificació/informe de necessitat insuficient o inexistent |
| `procedimiento_inadecuado` | procediment inadequat, negociat sense publicitat, contracte menor que supera el límit, contracte pont, adjudicació directa |
| `emergencia_injustificada` | emergència sin justificación / sin concurrir los supuestos del art. 120 LCSP |
| `enriquecimiento_injusto` | enriquiment injust, reconeixement extrajudicial, sense contracte/cobertura contractual, omissió de la funció interventora, nul·litat |
| `modificaciones_prorrogas` | modificacions, modificats, pròrrogues, preus contradictoris, excés d'amidament |
| `criterios_adjudicacion` | criteris d'adjudicació/valoració, judici de valor, fórmules, solvència, baixa temerària |
| `publicidad_transparencia` | publicitat, perfil de contractant, plataforma, ROCG/registre de contractes |
| `plazos` | terminis, retards, demora, període mitjà de pagament |
| `ejecucion_recepcion` | recepció, conformitat, penalitats, certificacions, garanties, factures, liquidació |
| `documentacion_expediente` | no consta / no figura documentació, informes preceptius, plecs, fiscalització prèvia, DACI/conflicte d'interessos |
| `presupuesto_valor_estimado` | valor estimat, pressupost base de licitació, preu de mercat, revisió de preus |
| `concurrencia` | un sol licitador / una sola oferta, no petició de tres ofertes |
| `otros` | hay incumplimiento ("incompliment", "irregular", "incidència") sin categoría (se elimina si el contrato tiene otras) |

`documentacion_expediente`, `plazos` y `ejecucion_recepcion` son categorías amplias; para
validar indicadores de riesgo de corrupción las más útiles son `fraccionamiento`,
`procedimiento_inadecuado`, `emergencia_injustificada`, `enriquecimiento_injusto`,
`necesidad_no_justificada`, `criterios_adjudicacion`, `concurrencia` y
`modificaciones_prorrogas`.

## Recuento (ejecución del 2026-12-11)

- 99 informes descubiertos y descargados; **57 con contratos extraídos**. Ningún volumen del
  sector instrumental (24) ni la mitad de los informes `entidad` produce contratos: no tienen
  tabla de muestra con identificador (las incidencias van en texto corrido o en cuadros de
  seguimiento de recomendaciones).
- **832 contratos**: 767 de tablas de muestra y 65 solo citados en el texto. **462 con
  incidencia** y **370 sin incidencia** asignada (8 de ellos con "no s'han observat
  incidències" explícito).
- Por tipo de informe (filas / con incidencia): `contratacion_general` 242 / 152,
  `contratacion_entidad` 238 / 104, `diversos_aspectos` 176 / 120, `entidad` 121 / 47,
  `contratacion_dana` 55 / 39.
- Por ejercicio: 2019: 72, 2020: 163, 2021: 97, 2022: 172, 2023: 67, 2024: 180, 2025: 81.
- 585 filas con código de expediente (el resto, sobre todo la Generalitat, solo con número de
  orden), 735 con importe, 11 con adjudicatario persona jurídica.
- Categorías (contratos con cada una): documentacion_expediente 252, ejecucion_recepcion 163,
  plazos 160, publicidad_transparencia 125, criterios_adjudicacion 110,
  modificaciones_prorrogas 57, presupuesto_valor_estimado 52, necesidad_no_justificada 38,
  procedimiento_inadecuado 34, emergencia_injustificada 32, enriquecimiento_injusto 26,
  otros 24, fraccionamiento 21, concurrencia 21.
- Vía de asignación (filas): cabecera 305, numero 123, codigo 108, todos 15.

**Revisión manual**: se revisaron ~55 filas con incidencia elegidas al azar (texto frente a
contrato): la asignación al contrato era correcta en casi todas (un caso dudoso en VAERSA
2020, donde el párrafo hablaba de otro expediente además del asignado). Las categorías son
más ruidosas: un contrato acumula las de todos sus párrafos y patrones amplios ("termini",
"no consta") disparan categorías secundarias. También se revisaron negativos buscando su
código en el texto: la mayoría solo aparece en la tabla; los fallos encontrados (viñetas con
"−", cabeceras sin puntuación, "supera el límit de la contractació menor") se corrigieron.

## Limitaciones conocidas

- **Negativos imperfectos**: "sin incidencia" significa que no se ha asignado ningún párrafo,
  no que la Sindicatura diga que el contrato está limpio. Incidencias redactadas como "en 6
  dels 11 expedients" sin decir cuáles, o descritas en apartados generales, no se asignan.
  `sin_incidencias_explicito` marca los pocos casos en que el informe lo dice.
- Tablas con formatos raros (filas centradas sin líneas en blanco, columnas pegadas,
  códigos partidos en dos líneas) dan filas con `expediente` u `objeto` incompletos o
  mezclados con otra columna (p. ej. `Medi 5 CMAYOR/2024/24Y05/0010 Ambient` en la tabla de
  la Generalitat del informe DANA, o `2024/212 Servei`).
- La numeración de la muestra se resuelve contra la tabla numerada más próxima; si un informe
  reinicia la numeración en varias tablas, una referencia en las conclusiones (antes de las
  tablas) se asigna a la primera.
- Las fiscalizaciones de entidades (`entidad`) y los volúmenes del sector instrumental tienen
  muchas incidencias de contratación en texto corrido sin identificador: no se extraen.
- Los informes posteriores a 2019 en castellano no existen en el listado (se usa la versión
  en valenciano); los patrones incluyen castellano por si acaso.
- Los extractos `texto` se anonimizan (DNI/NIE y tratamientos con nombre), pero conviene no
  publicarlos tal cual sin revisar.

## Prueba exploratoria del 11 de diciembre

Los cálculos y recomendaciones históricos de esta sección permiten reproducir el diagnóstico inicial. La validación publicada usa el criterio más restrictivo descrito al principio de esta ficha.

Factible para la mayoría de contratos con código. De 394 códigos distintos con "/" o "-" (≥ 5
caracteres), **324 aparecen literalmente** (sin distinguir mayúsculas) en `regcon.expediente`
o en `contratos.expediente` (PLACSP): 229 en REGCON (193 con un único registro) y 297 en
PLACSP (218 únicos). Ejemplos verificados:

| Informe | Expediente | Coincidencia |
|---|---|---|
| CHGUV 2025 | `CMAYOR/2025/HGUV0/1378` | REGCON 2025, Consorcio Hospital General Universitario, mantenimiento instalaciones eléctricas |
| Especial DANA | `CMAYOR/2025/26Y05/0010` | REGCON y PLACSP, Conselleria de Agricultura (S4611001A), reparación daños DANA |
| CVMC 2020 | `CNCC20/CVMC/02` | REGCON 2020, CVMC, servicio de limpieza |
| CHGUV 2019 | `CM-SU-67-2019` | REGCON 2019, CHGUV, equipos de manipulación de medicamentos |
| Bétera 2023-2024 | `5182/2024` | PLACSP, Junta de Gobierno del Ayuntamiento de Bétera (P4607200E), columnas para farolas |
| CHP Castelló 2020 | `CM48/2020` | REGCON y PLACSP, Consorcio Hospitalario Provincial de Castellón |

Recomendaciones para el cruce:

- Comparar el código normalizado (mayúsculas, sin espacios, sin ceros a la izquierda en cada
  grupo de dígitos y sin el sufijo de lote "(lot 1)", "/L07"...).
- Códigos cortos y genéricos (`2/2019`, `2024/82`) aparecen en muchos órganos: exigir además
  el órgano (`entidad`/`organo` del informe frente a `regcon.organo` o
  `contratos.organo_nombre`/`organo_nif`) y el año (`ejercicio`).
- Los contratos de la Generalitat identificados solo por número de orden (`num`, sin
  `expediente`) se pueden buscar en REGCON por conselleria (`organo`), año, importe
  aproximado y similitud del objeto (`rapidfuzz`).
- Los ayuntamientos usan su numeración interna (`58207/2023`), que en PLACSP suele coincidir
  con `contratos.expediente` del órgano municipal (filtrar por `organo_nif`).
