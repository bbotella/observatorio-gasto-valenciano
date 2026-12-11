# Retribuciones (GVA Oberta, descarga manual)

Fuente: sección «Retribuciones» de GVA Oberta, descargada a mano (`gvaoberta.gva.es` veta a los agentes de IA; ver `docs/fuentes/gvaoberta_manual.md`). Los ficheros están en `data/raw/manual/gvaoberta/retribuciones/<tipo>/` (299, de los que 2 son copias idénticas por sha256 según `indice.csv`).

Código: `ingest/retribuciones.py`. No accede a la red.

```
uv run python -m ingest.retribuciones
```

Salidas en `data/raw/gvaoberta_proc/` (no se versionan):

| Fichero | Contenido |
|---|---|
| `retribuciones_puestos.parquet` | Cuantías: una fila por puesto (y persona, si el documento la publica) y año |
| `retribuciones_nombramientos.parquet` | Actos de nombramiento y cese (DOGV): persona, puesto, nº de puesto, categoría, fechas |
| `retribuciones_documentos.parquet` | Estado de cada documento: método, filas extraídas y nota |
| `retribuciones_contraste.parquet` | Altos cargos: tabla de GVA Oberta frente a la tabla por categoría de las leyes de presupuestos |
| `ocr/fons_europeus.csv` | Transcripción manual de los PDF escaneados de fondos europeos (entrada del código) |

## Qué hay por tipo

| Tipo | Ficheros | Qué son | Filas extraídas |
|---|---|---|---|
| `altos_cargos` | 8 | 3 xlsx (uno es copia del otro), 1 ods, 3 PDF del DOGV (2024, 2025, 2026) y 1 PDF ajeno (INCAU 2016, evaluación de transparencia) | 50 `alto_cargo`, 46 `directivo_sanidad` (ods y Anexo II), 26 `eventual` |
| `sanidad` | 18 | 16 resoluciones de nombramiento (2017–2025) y 2 PDF del decreto de 2012 (anexo de denominaciones y funciones) | 16 nombramientos |
| `personal_eventual` | 268 | 1 copia del PDF de INCAU 2016 (no son retribuciones) y 90 gemelos en valenciano de un PDF en castellano; 177 resoluciones de nombramiento/cese (jul. 2023 – oct. 2026) y alguna corrección de errores | 232 actos (182 nombramientos, 50 ceses), 131 personas |
| `fons_europeus` | 5 | Resoluciones de nombramiento de direcciones de programa (2022, 2024); 4 son escaneos sin texto | 7 filas de puesto, 10 actos |

Lo que **no** hay: los PDF de `sanidad` y `personal_eventual` no fijan retribuciones, son nombramientos y ceses. Las cuantías salen de las tablas retributivas del Consell (ver abajo); la retribución individual de una persona se deduce del puesto y la categoría.

### `retribuciones_puestos`

Columnas: `anio`, `tipo` (`alto_cargo` | `directivo_sanidad` | `eventual` | `fondos_europeus`), `organismo`, `puesto`, `grupo_nivel`, `retribucion_anual`, `retribucion_tipo` (`tabla` = cuantía publicada; `tope` = límite máximo sin cuantía individual), `conceptos` (desglose mensual en texto `clave=valor; ...`), `persona`, `fecha_desde`, `fecha_hasta`, `fichero`, `pagina` (página del PDF u hoja de la hoja de cálculo).

| Tipo | Años | Filas | Fuente | Ejemplo |
|---|---|---|---|---|
| `alto_cargo` | 2016–2024 y 2026 | 5 por año (presidente, vicepresidente y conseller, secretario autonómico, subsecretario, director general) | xlsx (2016–2023), DOGV 2024 y 2026 (acuerdos de publicación de tablas retributivas, tabla 5) | Director/a general 2024 → 65.679,62 € |
| `directivo_sanidad` | 2022, 2023 | 11 y 15, con nombre | ods «Retribuciones de las personas con contrato de alta dirección de Sanidad» | Subdirector médico (Xàtiva-Ontinyent) 2023 → 75.284,30 € |
| `directivo_sanidad` | 2024, 2026 | 10 por año, sin nombre | DOGV, Anexo II, «cargos directivos» (códigos 41–50) | Gerente A (A1/30) 2024 → 66.270,50 €; 2026 → 69.284,26 € |
| `eventual` | 2024, 2026 | 13 por año (por descripción y categoría C1–C5) | DOGV, tabla 5 «personal eventual» | Director/a de gabinete (C1, GS-25) 2024 → 57.592,08 €; 2026 → 60.211,20 € |
| `fondos_europeus` | 2022, 2024 | 6 y 1 | transcripción manual | Dirección de programas: tope 61.312,68 € (2022) |

Cálculo de `retribucion_anual` en las tablas del DOGV: 12 × importe mensual total + 2 × paga extra (cargos con sueldo base, destino y específico); 12 × importe mensual (presidente, vicepresidente, conseller, secretario autonómico, sin pagas extra); eventuales: 12 × (grupo + complemento) + 2 × (grupo extra + complemento extra). Coincide con el total anual del xlsx y con la columna «Anual» del Anexo II.

En el ods de sanidad, `retribucion_anual` es la columna total (retribución + trienios). Seis filas de 2023 no traen importes en el original y quedan en nulo. `conceptos` conserva lo que figure en las columnas «trienios» y «retribución» tal cual: hay filas desplazadas en el original, no se interpreta.

**Personas.** Aparecen solo donde el documento las publica: el ods de alta dirección de sanidad (2022–2023), las resoluciones de nombramiento y cese, y las direcciones de programa. Son cargos públicos o de confianza nombrados oficialmente. El dato se queda en `data/raw/` y no se versiona. Los tests usan nombres ficticios.

### `retribuciones_nombramientos`

Columnas: `tipo`, `accion` (`nombramiento` | `cese`), `fecha_acto` (de la resolución), `fecha_efecto` (si el texto la da, también para listas: «con efectos de…», «los ceses tendrán efectos del día…»), `persona`, `puesto`, `num_puesto`, `categoria` (C1–C5, A1–A2 si consta), `organismo` (conselleria o, en sanidad, departamento u hospital), `fichero`, `metodo`.

Se leen resoluciones en castellano. Los DOGV de 2023 son bilingües a dos columnas y se extrae la columna derecha (castellano); los de 2024 en adelante vienen en dos PDF (`es` y `va`) y se descarta el `va` si existe `es`.

### Fondos europeos

Los cinco PDF son resoluciones de nombramiento de direcciones de programa para la gestión de fondos europeos (Plan de recuperación, transformación y resiliencia). Cuatro son escaneos sin capa de texto; se leyeron en pantalla (`pdftoppm`) y se transcribieron a mano a `data/raw/gvaoberta_proc/ocr/fons_europeus.csv`. El quinto (DOGV 2022/12141) tiene texto y se transcribió igual, junto con las dos personas y el cese que cita.

Los documentos no publican cuantías. El Decreto 121/2021 (DOGV 2021/9524, consultado en `dogv.gva.es`) fija que la retribución íntegra anual puede alcanzar como máximo la de director general según la ley de presupuestos, con 88 % fijo y 12 % variable por objetivos. Por eso `retribucion_tipo = tope` y `retribucion_anual` es la de director general del año (`retribucion_anual_con_extras` de `data/raw/altos_cargos/retribuciones.jsonl`), no un importe cobrado.

## Contraste con la tabla por categoría de las leyes de presupuestos

`ingest.altos_cargos` guarda la retribución por categoría del artículo 30 (2019–2024) y 33 (2025–) de cada ley de presupuestos. Este módulo no la duplica: `retribuciones_contraste.parquet` compara con la columna `retribucion_anual_con_extras`.

| Año | Resultado |
|---|---|
| 2016–2018 | Sin ley en la tabla: solo las tablas de GVA Oberta |
| 2019 | Tabla de GVA Oberta +2,38 % sobre la ley |
| 2020 | +2,00 % |
| 2021 | Coincide exactamente |
| 2022 | +1,47 % |
| 2023 | +0,49 % |
| 2024 | Coincide (tabla del DOGV de agosto de 2024) |
| 2025 | No hay tabla propia: la ley 6/2025 no incrementa (art. 33 y 36) y no consta un acuerdo con tablas |
| 2026 | Coincide exactamente (acuerdo con incremento del 1,5 %) |

Lectura probable de las diferencias de 2019, 2020, 2022 y 2023: las tablas de GVA Oberta reflejan las retribuciones tras los incrementos acordados durante el ejercicio (acuerdos del Consell), mientras que la ley recoge la cuantía inicial. Es una hipótesis: no se ha verificado con los acuerdos. Ojo con comparar series de años distintos: la tabla de la ley mide lo presupuestado y la de GVA Oberta lo vigente al cierre.

Las cuantías por categoría de alto cargo salen de las leyes; las de GVA Oberta añaden dos cosas: el desglose por concepto de subsecretarios y directores generales (sueldo base, destino y específico) y los 2016–2018, que la tabla de leyes no tiene. El personal eventual y los directivos de sanidad no están en la tabla por categoría de altos cargos.

## Qué se hace con las duplicidades y discrepancias

- **sha256**: se descartan los ficheros marcados como duplicados en `indice.csv` (un xlsx y la copia del PDF de INCAU 2016 en `personal_eventual`).
- **Tabla 2024**: la hoja «2024» del xlsx de enero de 2024 repite los importes de 2023. El xlsx de octubre de 2024 la sustituye. Si el DOGV publica el mismo año y cargo, prevalece el DOGV. El xlsx de octubre tiene un total anual del presidente de 80.193,00 €, que no es 12 × 6.681,16 = 80.173,92 € (el DOGV y la ley dan este último); además en el desglose del subsecretario el complemento específico dice 3.153,83 € y el DOGV 3.135,83 €.
- **2018 y 2019**: el xlsx trae dos bloques por semestre y uno de totales anuales; se toma el total.

## Cobertura y limitaciones

- **OCR**: 4 documentos (8 páginas) leídos visualmente; ninguno con OCR automático (no hay `tesseract`). Los 177 PDF restantes con entradas tienen texto.
- **Eventuales**: los nombramientos se extraen con expresiones regulares sobre texto libre. Se revisó una muestra, pero hay variantes sin cubrir. Seis actos no tienen `fecha_acto` (correcciones de errores y decretos). No se calcula la retribución de cada persona: el texto da la categoría solo en parte (`categoria` nulo en una parte de los actos) y la tabla 5 existe solo para 2024 y 2026. Los eventuales de 2023 y 2025 tienen cuantía solo por inferencia con la tabla del año más próximo (en 2025 la ley congela la retribución respecto a 2024).
- **Sanidad**: no hay cuantía por persona más allá del ods 2022–2023 (que no incluye todos los puestos). Los directivos de 2024 y 2026 tienen cuantía por tipo de puesto (códigos 41–50). Los nombramientos de 2017–2025 se ligan al puesto por `num_puesto`/denominación, no por cuantía. El Anexo II de 2025 no está en los ficheros descargados (el PDF de 2025 de `altos_cargos` es la Ley 6/2025 de presupuestos).
- **Decretos de 2012** (`sanidad`: denominaciones y funciones directivas): no tienen cuantías; no se procesan.
- **Altos cargos** con nombre: las resoluciones de nombramiento de directores generales o consellers que se cuelan en `personal_eventual` se excluyen; el seguimiento de altos cargos con nombre está en `ingest.altos_cargos`.
- **Pendiente**: un acuerdo con las tablas retributivas de 2025 (si se publicó) y los años 2017–2022 de eventuales y directivos de sanidad, que no están en los ficheros descargados.
