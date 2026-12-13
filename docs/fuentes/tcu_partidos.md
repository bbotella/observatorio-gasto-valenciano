# Tribunal de Cuentas: partidos, fundaciones, elecciones y grupos municipales

- **Fecha:** 13-12-2026.
- **Código:** `ingest/tcu_partidos.py` (tests: `tests/test_tcu_partidos.py`).
- **Uso:** `uv run python -m ingest.tcu_partidos` (descarga y extrae), `--sin-descarga` (solo
  extrae) y `--descubrir` (busca en el BOE resoluciones nuevas que no estén en el catálogo).
- **Salidas:** PDF y ficheros de control en `data/raw/tcu_partidos/`; tablas en
  `data/semillas/tcu_partidos/*.parquet`.

Forma parte de la línea de financiación de los partidos (`docs/fuentes/financiacion_partidos.md`).

## Acceso

| Sitio | Estado (13-12-2026) | Uso |
|---|---|---|
| `www.tcu.es` | No responde (tampoco `robots.txt`) | No se usa. |
| `www.boe.es` | `robots.txt` permisivo (solo prohíbe `/datos/pdfs/`, verificaciones, XML y versiones en otras lenguas) | Fuente principal. La Comisión Mixta para las Relaciones con el Tribunal de Cuentas publica cada resolución con el **informe íntegro** como anexo, en `/boe/dias/AAAA/MM/DD/pdfs/BOE-A-….pdf`. El catálogo se obtuvo con `buscar/boe.php` (sección III, departamento "Cortes Generales"). |
| `www.congreso.es` | `robots.txt` sin restricciones para estas rutas (`User-Agent: *` y solo unos PDF concretos del BOCG prohibidos). Responde 403 a `curl`, pero sí al cliente `httpx` de `ingest/http.py`. | Informes aún no publicados en el BOE: `/docu/inf_fiscTC/LegXV/251-N.pdf`. Los números se localizaron recorriendo las fichas de los expedientes 251/1-249 de la XV Legislatura en `/es/busqueda-de-iniciativas`. |

User-Agent genérico de `ingest/http.py` y al menos 1,2 s entre peticiones.

## Informes

| Clave (PDF en data/raw) | Informe | N.º TCu | Ejercicios | Fuente |
|---|---|---|---|---|
| BOE-A-2018-5694 | Estados contables de los partidos y aportaciones a sus fundaciones | (en el PDF) | 2014-2015 | BOE 26-4-2018 |
| BOE-A-2022-11615 | Ídem | 1.378 | 2016 | BOE 13-7-2022 |
| BOE-A-2024-13379 | Ídem | (en el PDF) | 2017 | BOE 2-7-2024 |
| BOE-A-2024-26886 | Cuentas anuales de los partidos | 1.532 | 2018-2019 | BOE 23-12-2024 |
| BOE-A-2024-27233 | Cuentas anuales de los partidos | 1.573 | 2020 | BOE 27-12-2024 |
| BOE-A-2024-13270 | Fundaciones y entidades vinculadas | 1.492 | 2018-2019 | BOE 1-7-2024 |
| BOE-A-2024-26885 | Fundaciones y entidades vinculadas | 1.533 | 2020 | BOE 23-12-2024 |
| BOE-A-2026-15347 | Fundaciones y entidades vinculadas (aprobado el 25-9-2025) | 1.642 | 2021-2022 | BOE 14-7-2026 |
| congreso_XV_251-234 | Fundaciones y entidades vinculadas (aprobado el 22-9-2026) | 1.697 | 2023 | Congreso |
| BOE-A-2021-1738 | Contabilidades electorales: Cortes Generales 28-4-2019 | | 2019 | BOE 6-2-2021 |
| BOE-A-2021-1737 | Contabilidades electorales: Parlamento Europeo 26-5-2019 | | 2019 | BOE 6-2-2021 |
| BOE-A-2021-14022 | Contabilidades electorales: locales 26-5-2019 | 1.422 | 2019 | BOE 18-8-2021 |
| BOE-A-2021-14021 | Contabilidades electorales: Cortes Generales 10-11-2019 | 1.425 | 2019 | BOE 18-8-2021 |
| congreso_XV_251-153 | Contabilidades electorales: locales 28-5-2023 | 1.612 | 2023 | Congreso |
| BOE-A-2026-8765 | Contabilidades electorales: Cortes Generales 23-7-2023 | 1.616 | 2023 | BOE 21-4-2026 |
| BOE-A-2026-8766 | Contabilidades electorales: Parlamento Europeo 9-6-2024 | 1.628 | 2024 | BOE 21-4-2026 |
| BOE-A-2024-27232 | Dotaciones a los grupos políticos municipales en las capitales de provincia | 1.554 | 2020-2022 | BOE 27-12-2024 |
| congreso_XV_251-159 | Moción sobre el régimen jurídico de las dotaciones a los grupos municipales (seguimiento del 1.554) | 1.620 | — | Congreso |
| BOE-A-2023-13173 | Moción sobre la financiación y el control de las formaciones políticas y sus fundaciones | 1.445 | — | BOE 2-6-2023 |

Los números y las fechas de aprobación por el Pleno se leen del propio PDF y quedan en
`informes.parquet`. Las mociones solo se descargan; no se extraen tablas de ellas.

## Tablas (`data/semillas/tcu_partidos/`)

Filas a 13-12-2026. `es_cv` marca formaciones, fundaciones o sedes valencianas por el nombre
(Compromís, Bloc, IdPV, Verds del País Valencià, PSPV, PPCV, EUPV, "País Valencià",
"Comunitat Valenciana", València, Alacant, Castelló…).

| Tabla | Filas | Contenido |
|---|---|---|
| `informes` | 19 | Catálogo con URL, fuente, n.º, fecha de aprobación y páginas. |
| `partidos_financiacion` | 3.438 | Formato largo: informe, ejercicio, formación, `tabla` (publica, privada, deuda, subv_electorales), `concepto`, importe. Conceptos: subvenciones estatales y autonómicas, aportaciones de Cortes Generales, asambleas autonómicas y entidades locales, total financiación pública; cuotas de afiliados, aportaciones de cargos públicos, donaciones (personas físicas; "donaciones privadas" en 2014-2015), ingresos electorales privados, otros recursos, total privado; deuda con entidades de crédito (electoral, hipotecaria, no hipotecaria), deuda con terceros (incluye microcréditos), total y % sobre el balance; subvenciones electorales. Ejercicios 2014-2020, 25-34 formaciones por año. |
| `fundaciones_totales` | 880 | Por fundación y ejercicio (2014-2023): donaciones y aportaciones, y subvenciones públicas (anexos). |
| `fundaciones_aportaciones` | 405 | Fichas de los informes de fundaciones (2018-2023): por tipo (personas físicas, **personas jurídicas**, aportaciones del partido, total), número e importe en especie y dinerario. Incluye el partido vinculado. |
| `fundaciones_subvenciones` | 208 | Subvenciones públicas por fundación, ejercicio y concedente (`concedente_cv`). |
| `fundaciones_personas_juridicas` | 7 | Personas jurídicas citadas por su nombre en los resultados (p. ej., convenios no comunicados). NIF si aparece (no aparece en ningún caso). |
| `electorales_formaciones` | 109 | Por proceso y formación: gastos ordinarios y por envíos justificados, envíos con derecho a subvención y propuesta de reducción (anexo resumen) y, de la ficha: límite de gastos, gastos computables, exceso, aportaciones privadas, **operaciones de endeudamiento**, adelantos de subvención, aportación del partido, total de recursos, deuda con proveedores y saldo de tesorería. En las locales solo se guardan formaciones valencianas o de ámbito estatal. |
| `electorales_entidades_133` | 51 | Entidades financieras (art. 133.3 LOREG) y proveedores (art. 133.5) que **no informaron** al Tribunal, con importe y formación (generales 2023 y europeas 2024). Solo personas jurídicas. |
| `capitales_grupos` | 66 | Valencia, Alicante y Castellón: dotación a los grupos 2020-2022, gastos de personal y materiales a cargo del ayuntamiento, por concejal y personal adscrito (anexos 2, 8, 9 y 10 del n.º 1.554). |
| `capitales_textos` | 46 | Frases del cuerpo del n.º 1.554 que citan Valencia, Alicante o Castellón. |
| `incidencias` | 831 | Frases de las secciones de cada formación sobre condonaciones, inmuebles y enajenaciones, deuda, donaciones, aportaciones, subvenciones a grupos o incumplimientos: todas las de formaciones valencianas; del resto, las que citan la CV, condonaciones o inmuebles. Columna `temas`. |

Ficheros de control en `data/raw/tcu_partidos/`:
- `validacion.csv`: una fila por anexo extraído (44). En los que tienen fila TOTAL se
  comprueba que la suma de las filas coincide con el total de cada columna; ahora no hay
  descuadres.
- `entidades_133_raw.jsonl`: todas las filas de los anexos del art. 133, **incluidas
  personas físicas** (no se copian a semillas).

## Cómo se extrae

- **Anexos tabulares** con `pdftotext -bbox`: el nombre es el texto de la izquierda y los
  importes, los tokens numéricos del final de la línea. Las columnas se anclan en el borde
  derecho de los valores de la fila TOTAL (o en los bordes que se repiten). Se corrigen el
  desplazamiento entre páginas pares e impares del BOE, las páginas compuestas a otra escala
  (transformación lineal por página) y las páginas apaisadas (texto girado). Los nombres en
  varias líneas se reconstruyen por proximidad vertical, teniendo en cuenta si la celda va
  centrada o arriba.
- **Fichas** con `pdftotext -layout` y expresiones regulares.
- **Configuración** por informe en `ANEXOS` (título del anexo, columnas y ejercicio). Un
  informe nuevo del mismo tipo suele necesitar solo una entrada nueva en `INFORMES` y `ANEXOS`.

## Limitaciones

- **Deuda por entidad de crédito: no existe en los informes.** Los informes de partidos dan
  la deuda con entidades de crédito por formación (electoral, hipotecaria y no hipotecaria),
  pero no el banco acreedor. Solo los informes electorales de 2023 y 2024 nombran entidades
  financieras, y únicamente las que **no** informaron al Tribunal (art. 133.3).
- **Relación de proveedores y entidades del art. 133 LOREG: no se publica completa.** Solo
  aparecen los que incumplieron la obligación de informar (anexo II de 2023 y 2024; en 2019,
  el informe solo dice cuántos son, sin nombres).
- **Donantes de las fundaciones: no se identifican.** El Tribunal publica el número y el
  importe de las donaciones de personas jurídicas por fundación, no los nombres ni el NIF.
  Solo se nombran entidades cuando hay una incidencia (BBK Fundazioa, Petronor, Grupo
  Eibar…).
- **Sedes territoriales.** Las cifras son por formación (consolidadas). Las sedes valencianas
  del PSOE (PSPV), PP (PPCV) o IU (EUPV) solo aparecen en el texto cuando hay una incidencia;
  por eso las incidencias se filtran por menciones a la CV. Compromís sí aparece como
  formación propia (con Bloc, IdPV y Verds dentro).
- **Condonaciones e inmuebles** no están tabulados: se recogen como frases en `incidencias`
  (17 frases sobre condonaciones y unas 460 sobre inmuebles o enajenaciones). Los balances de
  cada formación (anexos I y II por partido) no se extraen.
- **Locales.** Los informes no desglosan por municipio ni por provincia: el filtro valenciano
  es por nombre de la formación (Compromís, EUPV, Seguim Endavant P_València…). Las
  agrupaciones locales valencianas sin topónimo reconocible quedan fuera. En las locales de
  2023 (copia del Congreso) las fichas usan fuentes con la codificación alterada y no se
  pueden leer: solo se extrae el anexo resumen (gastos justificados, envíos y propuesta de
  reducción), sin límite, endeudamiento ni deuda con proveedores.
- **Cuentas de los partidos de 2021 en adelante:** el Tribunal no las había enviado a las
  Cortes a 13-12-2026 (el último informe de partidos en la XV Legislatura es el de 2020).
- **Subvención electoral concedida**: no figura en los informes; solo la propuesta de
  reducción. El importe concedido está en la BDNS y en las órdenes del Ministerio del Interior.
- **Nombres multilínea**: en algún caso aislado del anexo de las locales de 2019 una línea del
  nombre se asigna a la formación vecina (p. ej., "TIRAJANA" delante de "PARTIDO REGIONALISTA
  DE CANTABRIA"); los importes no se ven afectados. Hay variantes de nombre entre informes
  (mayúsculas, guiones, "Comunitat"/"Comunidad"): para unir ejercicios hay que normalizar.
- **Elecciones autonómicas**: las de Les Corts las fiscaliza la Sindicatura de Comptes, no el
  Tribunal (ver `financiacion_partidos.md`).
