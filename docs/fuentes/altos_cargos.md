# Altos cargos de la Generalitat Valenciana

Dataset de quién ocupó qué cargo de alto nivel, desde cuándo y hasta cuándo, y qué
retribución fija la Ley de Presupuestos para esa categoría. Sirve de base para cruzar con
BORME (cargos societarios), REGIA (reuniones con lobbies) y adjudicaciones.

Código: `ingest/altos_cargos.py` · Tests: `tests/test_altos_cargos.py` ·
Fixtures: `tests/fixtures/altos_cargos/`.

```
uv run python -m ingest.altos_cargos                  # índice + textos + parseo (reanudable)
uv run python -m ingest.altos_cargos --solo-derivar   # reparsea con lo ya descargado, sin red
```

Salidas en `data/raw/altos_cargos/` (gitignored): `nombramientos.jsonl`, `periodos.jsonl`,
`retribuciones.jsonl`, más `indice.jsonl` y `textos/` (caché de trabajo).

## Fuentes

| Fuente | Qué aporta | Acceso |
|---|---|---|
| DOGV (`dogv.gva.es`) | Decretos del Consell y del president de nombramiento y cese | API JSON pública vía `legal.dogv` (`buscar` + `disposicion`) |
| DOGV | Leyes anuales de Presupuestos (art. 30 hasta 2024, art. 33 desde 2025) | ídem |
| BOE (`boe.es`, API de datos abiertos, sumario) | Reales Decretos de nombramiento/cese del President de la Generalitat | `ingest.presidencia` |

No se consulta `gvaoberta.gva.es` ni `www.gva.es` (su `robots.txt` excluye a agentes Claude).
Peticiones con ≥ 1 s de pausa y User-Agent genérico de `ingest.http`.

## Presidencia en el BOE

La [tabla de Presidencia](https://bbotella.github.io/observatorio-gasto-valenciano/cargos#presidencia) enlaza cada real decreto con su texto oficial. El histórico contiene cinco actos publicados en cuatro ediciones desde 2019. El lector comprueba los identificadores de los actos con los [sumarios del BOE](https://www.boe.es/datosabiertos/api/api.php?lang=es). Desde la última fecha del histórico recorre los días que faltan hasta el último número publicado, incluidos fines de semana y ediciones extraordinarias.

- La fecha de firma usa el año del real decreto. La de publicación procede del sumario. Para conocer la fecha de efectos hay que consultar el texto de cada acto.
- En la reconstrucción interna de periodos se conserva la publicación como fecha inferida. La tabla pública separa la firma y la publicación. Se conservan las fuentes de la cronología política. Si aparece un acto posterior al inicio del último tramo abierto, se limita su representación gráfica hasta revisar la composición del Consell.
- Se archivan los sumarios con actos y el último que acredita el corte. `boe-sin-actos.json` guarda la huella SHA-256 de cada edición comprobada sin actos y un valor nulo para días sin publicación. La copia de `data/semillas/altos_cargos/` cubre el tramo revisado al incorporar la fuente. Las lecturas siguientes se guardan en la caché del proceso. Solo se acepta como día sin edición el mensaje de la API con código 404. Las ausencias recientes se vuelven a consultar.
- Un fallo de conexión, una fecha distinta, la desaparición de un acto o un título de Presidencia que no encaje en el patrón interrumpen la renovación del grupo. En tal caso se mantiene el último resultado validado. La ejecución con `--solo-derivar` trabaja en local y respeta los límites de fecha.

## Cobertura (ejecución del 2026-12-11)

* 600 decretos candidatos (2019-01-01 a 2026-12-11) de 1.997 decretos del DOGV; el resto de
  decretos no tiene título de nombramiento/cese.
* **1.184 actos**: 645 nombramientos y 539 ceses, de **523 personas** (clave `persona_id`; 578
  grafías distintas del nombre), 1.179 de DOGV y 5 de BOE.
* **751 periodos** (106 sin `desde` por nombramiento anterior a 2019; 199 abiertos).

Actos por año (fecha de efectos):

| Año | Nombramientos | Ceses |
|---|---|---|
| 2019 | 127 | 76 |
| 2020 | 32 | 24 |
| 2021 | 33 | 14 |
| 2022 | 36 | 32 |
| 2023 | 140 | 158 |
| 2024 | 85 | 65 |
| 2025 | 146 | 131 |
| 2026 | 46 | 39 |

Por categoría (actos): director general 659, secretario autonómico 230, subsecretario 116,
directivo del sector público 80, conseller 64, vicepresidente 21, presidente 5, director de
gabinete 5, comisionado 4.

Los picos son los cambios de gobierno: junio-julio 2019, julio 2023 (Mazón), julio y noviembre
de 2024 (remodelaciones; la de noviembre tras la DANA), y noviembre-diciembre 2025 (Pérez
Llorca).

## Esquema

`nombramientos.jsonl` (un registro por persona y acto):
`persona`, `persona_id`, `tipo` (nombramiento | cese), `cargo_texto` (literal del decreto),
`categoria`, `categoria_retributiva`, `organo`, `contexto` (rótulo de conselleria/entidad si el
decreto agrupa por departamentos), `fecha_decreto`, `fecha_dogv`, `fecha_efecto`,
`fecha_efecto_origen` (`decreto` | `inferido`), `numero_decreto`, `signatura` (código de inserción
DOGV `AAAA/NNNNN`, o identificador BOE), `numero_dogv`, `url`, `titulo`, `fuente`.

`periodos.jsonl`: `persona`, `persona_id`, `cargo_texto`, `categoria`, `categoria_retributiva`,
`organo`, `desde`, `hasta`, `cierre` (`cese` | `reasignacion` | `cambio_gobierno` | `abierto`),
decretos y URLs de nombramiento y cese.

`retribuciones.jsonl`: `ejercicio`, `categoria`, `retribucion_anual`,
`retribucion_anual_con_extras`, `sueldo_base`, `complemento_destino`, `complemento_especifico`,
`pagas_extra`, `fuente`, `articulo`, `signatura`, `url`, `derivado`.

## Reglas de parseo

1. Se buscan en el DOGV los decretos de cada mes y se filtran por título (nombra, cese,
   nombramiento, designa, renuncia...). Se descarga el texto de cada uno.
2. Se aísla la parte dispositiva (tras `DECRETO`/`DISPONGO`, hasta la firma `València, d de mes
   de aaaa`) y se recorre línea a línea con un estado `cese | nombramiento` que fijan las
   cabeceras (`El cese de:`, `El nombramiento de:`, `Primero/Segundo`...).
3. Formas admitidas: `El cese de X como Y`, `Nombrar a X director general de Y`, listas con
   guion `- X, como Y`, cargo primero (`Cesar como directora-gerenta de Z a X`), frases con varios
   ceses y nombramientos, varias personas con el mismo cargo y la errata `com` por `como`.
4. Nombre = texto previo a la primera palabra de cargo en minúscula; se valida (2-9 palabras
   con mayúscula inicial o partículas). Lo que no pasa la validación se descarta.
5. Categoría del cargo (`clasificar_cargo`): presidente, vicepresidente, conseller,
   secretario autonómico, subsecretario, director general, director de gabinete, comisionado y
   `directivo_sector_publico` (presidente/director/gerente de entidades del sector público
   nombrado por decreto, incluidos los decretos de "personal directivo"). Se excluyen vocales,
   miembros de consejos, rectores, consejos sociales, Consell Escolar, academias, etc.
6. `categoria_retributiva` sólo existe para las seis categorías de la Ley de Presupuestos
   (presidente, vicepresidente, conseller, secretario autonómico, subsecretario, director
   general). Un "director general de una entidad" se mapea a `director_general` por la
   denominación del cargo, sin comprobar que cobre lo mismo (ver limitaciones).
7. `fecha_efecto` sale de la cláusula de efectos del decreto: fecha expresa, `día siguiente a
   la publicación` (nombramientos), `día de la publicación` (ceses), o `con efectos del <fecha>`
   en el propio acto; si el decreto distingue ceses y nombramientos se usa la cláusula de cada
   uno. Si no hay cláusula se infiere (nombramiento: día siguiente; cese: día de publicación) y
   se marca `fecha_efecto_origen = inferido` (48 actos).
8. Periodos (`derivar_periodos`):
   * un cese cierra el periodo abierto de la persona (el del mismo cargo si hay varios);
   * nombrar a una persona en otro puesto de la Administración sin cese explícito cierra el
     anterior el día previo (`reasignacion`; cubre las reestructuraciones con cambio de nombre
     de la conselleria);
   * el decreto del president que nombra a todo el Consell (2019 y 2023) cierra los periodos
     de conseller/vicepresidente de quien no repite (`cambio_gobierno`); las remodelaciones
     parciales (2022, jul-2024, nov-2024, dic-2025) traen ceses explícitos;
   * `persona_id` = los dos últimos apellidos sin acentos, separando homónimos de apellidos
     cuando los nombres de pila no coinciden (`construir_ids`; p. ej. Susana y José Manuel
     Camarero Benítez): une variantes de grafía y de orden del nombre de pila (`Vicente José` /
     `José Vicente Barrera Simó`). Un cese casa con el periodo abierto por similitud de apellidos
     (≥ 0,85) con igual cargo y órgano para absorber erratas del DOGV.

## Retribuciones (Ley de Presupuestos)

[Consulta por ejercicio](https://bbotella.github.io/observatorio-gasto-valenciano/cargos?ejercicioLey=2025#retribuciones) · [Tablas de GVA Oberta](retribuciones.md) · [Control de importes](../../analysis/portal/retribuciones.py)

El portal busca las leyes en el [DOGV](https://dogv.gva.es/es/), comprueba la signatura y el identificador de cada texto y extrae el ejercicio del título. La fecha de publicación y el número de la ley pueden corresponder al año anterior. Se identifica el artículo por la rúbrica y se comprueba que las categorías y las reglas de pagas siguen siendo reconocibles. Los originales con recibo se guardan en `data/raw/ampliacion/ley-retribuciones-*.json`. El comando independiente aprovecha esos mismos documentos. Para reproducir las descargas antiguas sin conexión, lee las referencias de la semilla histórica.

En la comprobación de diciembre de 2026 se reprodujeron las 48 filas de la semilla del proyecto. Las [leyes de 2025](https://www.boe.es/ccaa/dogv/2025/10120/r00001-00421.pdf#page=30) y [2026](https://www.boe.es/eli/es-vc/l/2026/07/22/4) recogen las retribuciones en el artículo 33. La ley de 2025 sí incluye importes. Falta ese ejercicio en la copia de las tablas de GVA Oberta. En 2019, 2020, 2022 y 2023 hay diferencias entre ambas fuentes. Se muestran sin atribuirles una causa.

Tabla extraída del artículo "Retribuciones de las personas que ocupen puestos de altos cargos"
de cada ley (importes en euros, **referidos a doce mensualidades, sin pagas extraordinarias** para
los miembros del Consell y secretarios autonómicos):

| Ejercicio | Ley | President | Vicepresidente / conseller | Sec. autonómico | Subsecretario | Director general |
|---|---|---|---|---|---|---|
| 2019 | 28/2018 | 70.182,24 | 59.785,80 | 59.772,12 | 57.104,04 | 55.326,00 |
| 2020 | 10/2019 | 71.937,00 | 61.280,52 | 61.266,60 | 58.532,16 | 56.709,36 |
| 2021 | 4/2020 | 73.375,80 | 62.506,20 | 62.492,04 | 59.703,00 | 57.843,84 |
| 2022 | 8/2021 | 74.843,28 | 63.756,36 | 63.741,84 | 60.897,12 | 59.000,76 |
| 2023 | 9/2022 | 77.842,56 | 66.311,28 | 66.296,28 | 63.337,44 | 61.365,12 |
| 2024 | 8/2023 | 80.173,92 | 68.297,40 | 68.281,92 | 65.234,52 (*) | 63.203,04 (*) |
| 2025 | 6/2025 | 80.173,92 | 68.297,40 | 68.281,92 | 65.234,52 | 63.203,04 |
| 2026 | 4/2026 | 83.819,88 | 71.403,12 | 71.387,04 | 68.200,92 | 66.077,16 |

Subsecretarios y directores generales se fijan por tres conceptos (sueldo base, complemento de
destino y complemento específico, "referidos a doce mensualidades") más dos pagas extraordinarias
de una mensualidad de sueldo base. `retribucion_anual` = suma de los tres conceptos;
`retribucion_anual_con_extras` suma además `2 × sueldo_base / 12`. Se interpreta que los tres
importes son anuales (coherente con la escala de consellers y secretarios autonómicos); si se
leyesen como mensuales los importes serían 12 veces mayores y poco verosímiles.

(*) La Ley 8/2023 (ejercicio 2024) no repite la tabla de subsecretarios y directores generales.
La Ley 6/2025 (2025) dice que no hay incremento respecto de las vigentes a 31-12-2024, así que
se copia el valor de 2025 a 2024 con `derivado = true`.

Ejercicio 2025: la ley se publicó el 31-05-2025 (presupuesto prorrogado hasta entonces) y la de
2026 el 10-08-2026; la tabla de la ley de cada ejercicio es el importe anual aprobado, no
exactamente lo cobrado mes a mes durante la prórroga (el prorrogado equivale a las cifras
vigentes a 31-12 del año anterior).

Las leyes publicadas también en el BOE llevan el mismo texto; sólo se descargó la versión DOGV.

## Verificación

* **Hechos conocidos.** Julio de 2023 (Decreto 11/2023): salen 9 miembros del Consell (2
  vicepresidencias y 7 consellers más) con efectos del 20-07-2023, exactamente los nombrados
  por Mazón (Barrera, Camarero, Merino, Núñez, Gómez, Rovira, Aguirre, Pradas, Montes). El
  periodo de Puig acaba el 15-07-2023 (RD 645/2023) y empieza Mazón (RD 646/2023); Pérez Llorca
  empieza el 29-11-2025 (RD 1080/2025).
* **Revisión manual de 55 actos** (dos muestras aleatorias de 25 y 30 sobre el texto del DOGV):
  nombre, cargo y tipo (nombramiento/cese) correctos en 55/55 tras corregir los fallos que la
  primera muestra destapó. Encontró: (a) un fallo grave de parseo que se comía la inicial de los
  nombres que empiezan por `A` en listas con guion (se perdían 59 actos; corregido y cubierto
  por test), (b) fechas de cese tomadas de la cláusula de nombramientos cuando ambas iban en la
  misma frase (corregido), (c) rótulos de `contexto` erróneos (mejorados; el campo es best
  effort). Precisión de nombre/cargo/tipo ≈ 100 % en la muestra (IC 95 % aproximado, 94-100 %).
  Fecha de efectos plausible según la cláusula del decreto en todos.
* **Recall (heurístico).** Frente a las líneas de los decretos que mencionan director general,
  subsecretario, secretario autonómico o conseller junto a un nombre, se recupera el 98,9 %
  (1.026 de 1.038). Los fallos restantes son erratas del DOGV, decretos que nombran a
  varias personas en frases que el parser no divide y cargos duplicados en el mismo decreto.
* **Plausibilidad de plantilla.** Con los periodos derivados hay 11 miembros del Consell (9
  consellers y 2 vicepresidentes) a finales de 2019-2022 y 9-11 desde 2023, 25-30 secretarios
  autonómicos y 11-13 subsecretarios (15 consellerias aprox.), pero 81-102 directores generales
  activos según la fecha, algo por encima de lo esperable por periodos que quedan abiertos
  (ver limitaciones).

## Limitaciones y huecos conocidos

* **Periodos abiertos sobreestimados.** Si un cese no consta en un decreto parseable (p. ej.
  por errata del apellido distinta de las que cubre el emparejamiento difuso, o porque el cargo
  desaparece en una reestructuración sin decreto de cese), el periodo queda `abierto`. Conviene
  tratar `hasta = null` anterior a un cambio de gobierno como incierto. 108 periodos no tienen
  `desde` (nombrados antes de 2019 y cesados en el rango).
* **Fecha de efectos inferida** en 48 actos sin cláusula (nombramiento: día siguiente al DOGV).
  Los presidentes usan la fecha de publicación del BOE, no la de toma de posesión; el primer mandato de Puig (2015) queda fuera: su periodo empieza el 15-06-2019.
* **Categorías no cubiertas:** delegados del Consell en las provincias, secretario y portavoz del
  Consell (nombrados dentro de los decretos del Consell, sin retribución propia), directores
  adjuntos/subdirectores generales de entidades salvo en decretos de "personal directivo",
  comisionados designados con redacción atípica (p. ej. Decreto 18/2019 de la Vega Baja), y
  decretos cuyo texto vino vacío en la API (p. ej. 2021/6940).
* **Presidente:** sólo los cinco actos del BOE enumerados; no se recorre el BOE de forma exhaustiva.
* **Retribución ≠ cobro real.** Es la categoría de la Ley: no incluye trienios, complementos de
  funcionarios que optan por su retribución de origen (art. 30.3/33.3), ni las retribuciones del
  personal directivo del sector público, que fija el Decreto 95/2016 caso a caso. Los
  `directivo_sector_publico` y `director_gabinete` no tienen `categoria_retributiva`. Los
  "directores generales" de entidades se asimilan a `director_general` sólo por la
  denominación; algunos pueden tener otro régimen (p. ej. rango de secretario autonómico).
* Nombres: sólo se guarda el nombre público del cargo; no se recoge DNI, domicilio ni otros
  datos personales. `persona_id` puede unir a dos personas distintas con los mismos apellidos y un nombre de pila
  en común, o separar a la misma persona si su nombre de pila varía mucho.
* Los decretos pueden publicarse con retraso respecto a su firma; se usan `fecha_decreto`,
  `fecha_dogv` y `fecha_efecto` por separado.
