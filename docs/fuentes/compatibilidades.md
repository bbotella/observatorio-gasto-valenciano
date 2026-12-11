# Autorizaciones de compatibilidad (GVA Oberta)

Los empleados públicos necesitan autorización para ejercer una segunda actividad, pública o privada. GVA Oberta publica cada trimestre las que se han concedido (y, en Sanidad, los ceses). Sirven para ver **qué actividad privada y en qué empresa o entidad** se autoriza a personal de qué organismo o puesto, y cruzarlo con la contratación y las ayudas.

**Privacidad.** Los listados traen el nombre y los apellidos de cada persona; algunos de Justicia de 2025 traen también el DNI. El nombre se guarda en la columna `persona` de `data/raw/gvaoberta_proc/compatibilidades.parquet`. Es un dato personal: **el parquet se queda en local y no se publica ni se copia a `site/` ni a `warehouse/`**. El DNI no se guarda. Cualquier uso público debe agregar por organismo, puesto o entidad y no mostrar `persona`.

## Origen y extracción

Descarga manual (`docs/fuentes/gvaoberta_manual.md`) en `data/raw/manual/gvaoberta/compatibilidades/<año>/T<trimestre>_*`. Se extrae con `uv run python -m ingest.compatibilidades`, sin red. Los PDF se leen con `pdftotext -layout` (poppler).

| Ámbito | Qué es | Formato | Años |
|---|---|---|---|
| `general` | Listado de la Dirección General de Función Pública («Reconeixements de compatibilitat», informe LIST122): personal de las consellerias y organismos | ODT (2022 T1–T3), RTF (2022 T4 – 2026 T1) | 2022–2026 |
| `justicia` | Personal de la Administración de Justicia (DGMRAJ, hoy DGJYA) | PDF (2022 T1–T2), DOCX (2023 T1 – 2025 T4) | 2022–2025 |
| `sanidad` | Personal sanitario de la Conselleria de Sanitat, con bloques de autorizaciones y de ceses, privadas y públicas | XLS | 2022 T1 – 2025 T3 |

`2017/12223.pdf` no es un listado: es la ley de presupuestos de 2018 (DOGV de 30-12-2017, 317 páginas), probablemente descargada por error. Se omite.

## Cobertura (filas = autorizaciones, ceses incluidos)

| Año | T | general | justicia | sanidad |
|---|---|---:|---:|---:|
| 2022 | 1 | 24 | 2 | 75 |
| 2022 | 2 | 13 | 3 | 48 |
| 2022 | 3 | 33 | – | – |
| 2022 | 4 | 40 | – | – |
| 2023 | 1 | 30 | 3 | 53 |
| 2023 | 2 | – | 4 | 51 |
| 2023 | 3 | 33 | 6 | 85 |
| 2023 | 4 | 62 | 7 | 53 |
| 2024 | 1 | 19 | 4 | 69 |
| 2024 | 2 | 12 | 0 (sin concesiones) | – |
| 2024 | 3 | 49 | 8 | 66 |
| 2024 | 4 | 35 | 8 | 93 |
| 2025 | 1 | 25 | 2 | 75 |
| 2025 | 2 | 15 | 4 | 113 |
| 2025 | 3 | 37 | 12 | 46 |
| 2025 | 4 | 46 | 8 | – |
| 2026 | 1 | 26 | – | – |

Total: 1.397 filas (499 generales, 71 de Justicia, 827 de Sanidad). Faltan los ficheros de Justicia 2022 T3–T4 y 2026 T1, los de Sanidad 2022 T3–T4, 2024 T2, 2025 T4 y 2026 T1, y el general de 2023 T2: no están en la descarga (o no se publicaron). El fichero general de 2022 T1 no lleva prefijo de trimestre; se deduce de su cabecera («des de l'1/01/2022 fins al 31/03/2022»).

Privadas con entidad identificada y que no es la propia persona: general 107 de 165, sanidad 158 de 333, justicia 8 de 19.

## Campos

| Columna | Contenido |
|---|---|
| `anio`, `trimestre` | De la carpeta y del prefijo `T<n>_` del fichero |
| `ambito` | `general`, `justicia` o `sanidad` |
| `organismo` | General: conselleria u organismo («Òrgan»). Justicia: centro directivo (DGMRAJ/DGJYA). Sanidad: la columna «Secció», casi siempre vacía |
| `centro` | General: centro o dirección general bajo el órgano. Justicia: juzgado, IML, fiscalía. Sanidad: departamento de salud o centro directivo |
| `puesto` | Solo Sanidad: «Tipus d'activitat» (categoría o plaza: FEA, enfermera, médico SAMU…). Los listados general y de Justicia no dan el puesto |
| `actividad` | Texto de la actividad compatibilizada tal como se publica |
| `cargo_actividad` | Parte de `actividad` antes de « - » (general); en el resto, igual que `actividad` |
| `entidad` | Empresa o entidad donde se ejerce. General: tras « - » en «Càrrec - Empresa». Justicia y Sanidad: **inferida** del texto libre (sociedad S.L./S.A., clínica, hospital, universidad, siglas UMH/UJI…) |
| `entidad_inferida` | `true` si `entidad` se infirió del texto libre (Justicia y Sanidad); es heurística y puede ser parcial |
| `entidad_es_propia` | `true` si la «entidad» comparte al menos dos palabras con el nombre de la persona: autónomo que figura con su nombre. Conviene excluirlo al buscar empresas |
| `tipo_actividad` | `publica` o `privada`. En general y Justicia, de la columna «Activ./Tipo»; en Sanidad, del bloque o la hoja |
| `duracion` | General: «Duració» (curso académico, «mientras no varíen las condiciones»…) |
| `fecha_resolucion` | Fecha de resolución; en los ceses de Sanidad, la fecha del cese |
| `sentido` | `concedida`, o `cese` (bloques «ha cessat la compatibilitat» de Sanidad). Los listados solo publican concesiones; no hay denegaciones |
| `persona` | «APELLIDOS, NOMBRE». Dato personal, ver aviso |
| `fichero`, `pagina`, `fila` | Origen. `pagina` es la del listado (no existe en Sanidad); `fila` es el orden del bloque en la página o, en Sanidad, el número de fila de la hoja (base 1) |

## Limitaciones

- **Alcance.** Solo son autorizaciones nuevas del trimestre, no el stock de personas con compatibilidad. Los listados generales son cortos: unas 25–60 por trimestre.
- **Texto libre.** La actividad y la entidad de Justicia y Sanidad vienen en texto libre sin separador. `entidad` solo se infiere cuando hay una marca clara (más del 50 % de las privadas de Sanidad quedan sin entidad: «consulta propia», «médico SAMU»…). Algunas entidades de Sanidad arrastran palabras del puesto o llegan truncadas.
- **Universidades.** La mayoría de las públicas son profesor asociado en una universidad. Las denominaciones no están normalizadas («UNIVERSITAT DE VALÈNCIA», «UNIVERSIDAD VALENCIA»…).
- **RTF de Función Pública.** Oracle Reports exporta cada celda como un recuadro con posición absoluta. El parser ancla cada registro en su fecha de resolución y reparte el resto de recuadros por la posición vertical. Funciona en casi todas las páginas; 2024 T2 (p. 2) y 2025 T2 (p. 2) se editaron a mano: faltan recuadros o hay varias actividades de una persona fundidas, y algún registro sale sin nombre o con la actividad parcial. Las duraciones se separan por prefijo («CURS…», «DES DE…»).
- **ODT de 2022.** Texto monoespaciado con columnas de ancho fijo. El órgano y el centro comparten columna: el órgano se une con su línea siguiente solo si la primera parece cortada, de modo que a veces el centro se mezcla con el órgano o sale vacío. Un registro partido entre dos páginas puede salir duplicado (en 2022 T1, un caso).
- **Justicia 2022 (PDF).** Los PDF solo tienen 2 y 3 registros, con columnas desalineadas con la cabecera. Se leen por las posiciones de la primera línea de cada bloque. En 2022 T2 hay una fecha con errata (`16/06/22022`) que se corrige a 2022.
- **Sanidad (XLS).** Cada libro lleva una hoja `Taula` con cuatro bloques apilados (privada y pública, autorizadas y cesadas) y una hoja `Hoja1` sobrante, con restos de 2018, que se descarta. En 2025 T2 y T3 cada bloque es una hoja. La columna «Tipus d'activitat» es la plaza de la persona, no la actividad privada, que va en «Lloc de treball, càrrec o activitat».
- **Personas repetidas.** La misma persona puede aparecer en varias filas (varias actividades o trimestres consecutivos) y no hay identificador estable salvo el nombre.
- **Organismo.** Los nombres de las consellerias cambian de legislatura (p. ej. «Hisenda i Model Econòmic» → «Hisenda i Economia») y no se han normalizado.

## Qué queda pendiente

- Normalizar universidades y consellerias, y extraer la entidad de los textos de Sanidad con un diccionario.
- Cruzar `entidad` privada con empresas adjudicatarias (NIF vía BORME) y con el organismo de la persona, para marcar compatibilidades con proveedores del propio departamento.
- Completar los trimestres que faltan si GVA Oberta los publica.
