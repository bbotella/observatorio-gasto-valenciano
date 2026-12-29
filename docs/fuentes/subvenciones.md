# Subvenciones: BDNS / Sistema Nacional de Publicidad de Subvenciones (SNPSAP)

Módulo: `ingest/bdns.py` · Tests: `tests/test_bdns.py` · Fixtures: `tests/fixtures/bdns/`

## Acceso

- **API REST pública, sin clave**: `https://www.infosubvenciones.es/bdnstrans/api/`
- **Especificación OpenAPI 3** (v1.1.0):
  `https://www.infosubvenciones.es/bdnstrans/estaticos/doc/snpsap-api.json`
- Todas las peticiones llevan `vpd=GE` (portal general).
- Formato: JSON. Hay endpoints `/exportar?tipoDoc=csv|xlsx|pdf` con los mismos filtros.

| Endpoint | Uso |
|---|---|
| `GET /organos?vpd=GE&idAdmon=A\|L\|C\|O` | Árbol de órganos convocantes (A autonómica, L local, C Estado, O otros) |
| `GET /organos/agrupacion?idAdmon=L` | Municipios por provincia con código INE (6 dígitos) |
| `GET /convocatorias/busqueda` | Convocatorias (paginado) |
| `GET /convocatorias?numConv=N` | Detalle de una convocatoria: tipo, presupuesto, bases, beneficiarios elegibles, documentos |
| `GET /concesiones/busqueda` | Concesiones (paginado) |
| `GET /ayudasestado/busqueda`, `/minimis/busqueda` | Ayudas de Estado y de minimis |
| `GET /grandesbeneficiarios/busqueda`, `/partidospoliticos/busqueda`, `/sanciones/busqueda` | Otros registros públicos |
| `GET /instrumentos`, `/finalidades`, `/regiones`, `/actividades`, `/reglamentos` | Catálogos |

### Parámetros de búsqueda (concesiones)

`page` (desde 0), `pageSize` (probado hasta 5000; usamos 2000), `order`, `direccion`,
`fechaDesde`/`fechaHasta` (**fecha de concesión**, formato `dd/mm/aaaa`),
`fechaRegInicio`/`fechaRegFin` (fecha de registro en BDNS), `tipoAdministracion`,
`organos` (lista separada por comas), `regiones`, `nifCif` (NIF exacto del beneficiario),
`beneficiario` (idPersona), `instrumentos`, `actividad`, `finalidad`, `numeroConvocatoria`,
`codConcesion`, `descripcion`. En convocatorias `fechaDesde/Hasta` filtran por fecha de
recepción.

Respuesta paginada tipo Spring: `content[]`, `totalElements`, `totalPages`, `last`,
`number`, más un campo `advertencia` con el aviso legal.

### Una misma concesión en distintos meses

La BDNS puede modificar la fecha de concesión y el importe. Cuando la ayuda reaparece en otro fichero mensual, se conserva su ID una sola vez. El [almacén](../../warehouse/build.py) da prioridad a la fecha de alta más reciente. Si coincide o falta en todas las versiones, se usa la última fila en el orden de los ficheros mensuales y de sus registros. La aproximación de municipios con ayudas DANA usa esa misma selección al reconstruir el almacén.

La fecha de alta sirve para elegir una versión. El ejercicio de la ayuda procede de la fecha de concesión. Cambiar una fecha puede trasladar un registro a otro ejercicio. El criterio solo compara las versiones que se hayan recibido y no detecta por sí solo si una obra sustituye a otra con un identificador distinto.

### Planifica de Alicante y las modificaciones de obra

La [convocatoria 688275](https://www.infosubvenciones.es/bdnstrans/api/convocatorias?vpd=GE&numConv=688275)
corresponde a Planifica 2024–2027. En el anexo inicial hay 265 obras. El [acuerdo de 26 de diciembre de 2024, pp. 1 y 2](https://www.infosubvenciones.es/bdnstrans/api/convocatorias/documentos?idDocumento=1190501)
añade las obras 266 a 274. Ese acuerdo aporta 4.389.253,99 € de financiación provincial para
Beniarrés, Benidoleig, Elda, Ibi, Parcent y Villena. Se cuentan la obra y la redacción del
proyecto. Las anualidades y los reajustes quedan fuera de esa suma.

En cada publicación, el [cruce por entidad](../../analysis/portal/planifica_bdns.py) compara
la aportación provincial original o ampliada con las concesiones vigentes en las fichas
BDNS. Usa el INE y el NIF de INVENS para los ayuntamientos y las tres correspondencias
revisadas de entidades locales menores. Una ausencia se muestra sin importe. El cálculo
se hace en céntimos. La BDNS puede agrupar varias obras o dar de alta otra versión de
una ayuda. Coincidir en importe por NIF no prueba que cada concesión esté vinculada a
una obra concreta ni que se haya pagado.

La [selección documental](../../data/semillas/planifica.json) conserva las huellas de
los 36 PDF, la ficha, el JSON y el CSV consultados el 29 de diciembre de 2026.
Se contrastaron los códigos, beneficiarios, fechas e importes de las 277 concesiones
con los dos listados oficiales y las fichas del portal. En 138 de 144 entidades
coinciden los importes agregados. Las otras seis se explican en la tabla.

| Entidad | BDNS menos asignación | Lectura a la fecha de consulta |
|---|---:|---|
| [Algorfa](https://www.infosubvenciones.es/bdnstrans/api/convocatorias/documentos?idDocumento=1557765#page=2) | −441,02 € | El importe revisado cuadra. Dos obras distintas reciben 40.625,74 € cada una. |
| [Cox](https://www.infosubvenciones.es/bdnstrans/api/convocatorias/documentos?idDocumento=1420749) | −6.744,36 € | La BDNS coincide con la suma provincial de obra y proyecto que recoge el decreto. |
| [Callosa de Segura](https://www.infosubvenciones.es/bdnstrans/api/convocatorias/documentos?idDocumento=1584666#page=2) | +421.565,99 € | Una obra sustituye a tres sin aumentar la subvención. En el listado persisten los importes de dos obras anteriores. |
| [Elx/Elche](https://www.infosubvenciones.es/bdnstrans/api/convocatorias/documentos?idDocumento=1446053#page=2) | +776.250,00 € | La obra nueva agrupa la aportación provincial de dos actuaciones. El importe de la 109 sigue en otra concesión. |
| [Aigües](https://www.infosubvenciones.es/bdnstrans/api/convocatorias/documentos?idDocumento=1084957#page=3) | +450.877,46 € | Dos códigos con el mismo importe y fecha. No se ha podido confirmar la correspondencia por obra. |
| [L’Atzúbia](https://www.infosubvenciones.es/bdnstrans/api/convocatorias/documentos?idDocumento=1408035#page=3) | −39.000,43 € | La resolución distribuye 196.248,11 € y 157.247,68 €. En la BDNS aparece dos veces la segunda cuantía. |

El cruce conserva todos los códigos distintos de la BDNS. Las diferencias no acreditan
dobles pagos. Si cambian las obras o los códigos, las fechas o los importes de una ficha
revisada, se retira la nota anterior. La selección de documentos identifica una
convocatoria plurianual concreta y se fecha independientemente del cálculo automático.

## Filtro por administración de la Comunitat Valenciana

- **Generalitat**: hijos del nodo `COMUNITAT VALENCIANA` (id 9) en `/organos?idAdmon=A`
  (126 órganos: consellerias, IVF, IVACE, LABORA, fundaciones, consorcios...).
- **Entidades locales**: en `/organos?idAdmon=L`, provincias `ALACANT / ALICANTE` (26),
  `CASTELLÓ / CASTELLÓN` (25) y `VALÈNCIA / VALENCIA` (24) → municipio → entidad
  (ayuntamiento, organismos autónomos, diputación y sus OOAA, mancomunidades). 462 entidades.
- **Otros** (`idAdmon=O`): universidades públicas valencianas, cámaras de comercio,
  consorcio de bomberos de Alicante (seleccionados por nombre).
- **Importante**: `organos` sólo acepta ids **hoja** (nivel 2 en A, nivel 3 en L). Pasar el
  id de la CA (9) o de la provincia devuelve 0 resultados. Los ids de nodos intermedios y
  hojas se solapan numéricamente (p. ej. 2560 es el municipio ADEMUZ y también el
  AYUNTAMIENTO DE AGULLENT), así que hay que usar siempre el nivel hoja.
- **WAF**: una URL con ~460 ids devuelve HTTP 200 con una página HTML "Página Rechazada".
  El módulo trocea en lotes de 80 ids y detecta la respuesta no-JSON (`BDNSError`).
- `regiones` filtra por **región de impacto** (NUTS), no por órgano convocante.

Volumen de referencia (enero 2024, CV): 419 concesiones (44,6 M€; 214 autonómicas,
203 locales, 2 otros) y 495 convocatorias.

## Campos

### Concesión (`/concesiones/busqueda`) → registro normalizado

| API | Normalizado | Nota |
|---|---|---|
| `id`, `codConcesion` | `id`, `cod_concesion` | Prefijo SB=subvención, PR=préstamo, GR=garantía |
| `fechaConcesion`, `fechaAlta` | `fecha_concesion`, `fecha_alta` | alta = registro en BDNS (retraso de registro: indicador útil) |
| `beneficiario` | `beneficiario_nif`, `beneficiario_nombre` | Viene como `"B40590325 NOMBRE SL"`; se separa |
| `idPersona` | `beneficiario_id_persona` | Id interno estable del beneficiario |
| `importe`, `ayudaEquivalente` | `importe`, `ayuda_equivalente` | € |
| `instrumento` | `instrumento` | Subvención / Préstamo / Garantía / Ventaja fiscal / ... |
| `numeroConvocatoria`, `idConvocatoria`, `convocatoria` | `num_convocatoria`, `id_convocatoria`, `convocatoria` | Enlace con el detalle |
| `nivel1/2/3`, `codigoInvente` | idem | Órgano concedente (nivel3 = entidad concreta) |
| `urlBR` | `url_bases` | Bases reguladoras |

### Detalle de convocatoria (`/convocatorias?numConv=`)

`tipoConvocatoria`, `presupuestoTotal`, `instrumentos`, `tiposBeneficiarios`, `sectores`,
`regiones`, `descripcionFinalidad`, `descripcionBasesReguladoras`, `urlBasesReguladoras`,
`sePublicaDiarioOficial`, `fechaInicioSolicitud`/`fechaFinSolicitud`, `ayudaEstado`,
`fondos`, `mrr`, `documentos`, `anuncios`.

**Concesión directa / nominativa**: `tipoConvocatoria` toma (observado en CV 2025)
`Concurrencia competitiva - canónica`, `Concesión directa - canónica` y
`Concesión directa - instrumental`. "Instrumental" es la convocatoria que se da de alta
sólo para poder registrar concesiones directas (art. 22.2 LGS: nominativas en
presupuesto, impuestas por ley o excepcionales). La BDNS **no distingue explícitamente la
nominativa**: el módulo marca `concesion_directa`, `instrumental` y `nominativa` (esta
última por heurística: "nominativ" en el tipo o en el título). El detalle requiere una
petición por convocatoria (cachéada).

## Licencia y condiciones

Aviso legal: <https://www.infosubvenciones.es/bdnstrans/GE/es/avisolegal>. La propia API
advierte de que la reutilización está "sujeta a restricciones y consideraciones legales"
(datos personales de beneficiarios; art. 20 LGS y RD 130/2019), de que los datos son
dinámicos (correcciones y eliminaciones posteriores) y de que se pueden aplicar
**restricciones de acceso por abuso**. Recomendación: peticiones secuenciales, por meses,
con caché; citar la fuente.

## Limitaciones

- **Personas físicas**: el NIF aparece seudonimizado (`***1234**`) y la publicación de
  concesiones a personas físicas se retira tras el plazo legal; no permiten cruces fiables.
- **Cobertura municipal incompleta**: el árbol de órganos locales sólo incluye municipios
  que han dado de alta algún órgano (≈407 de 542 municipios de la CV aparecen en
  `/organos/agrupacion`). Ausencia en BDNS ≠ ausencia de subvenciones (posible
  incumplimiento de la obligación de remitir, art. 20 LGS — es en sí un indicador).
- Retraso de registro: `fechaAlta` puede ser meses posterior a `fechaConcesion`; una descarga
  reciente infrarrepresenta los últimos meses. Reprocesar periódicamente.
- Los órganos cambian de id/denominación con las reestructuraciones del Consell (aparecen
  entradas "*** CÓDIGO ANTIGUO ..."); `organos_cv()` incluye ambos.
- El filtro por fecha de convocatoria es la fecha de recepción en BDNS, no la de publicación.

## Uso

```bash
uv run python -m ingest.bdns concesiones 2024-01-01 2024-12-31   # -> data/raw/bdns/concesiones_AAAAMM.jsonl
uv run python -m ingest.bdns convocatorias 2024-01-01 2024-12-31
```

```python
from ingest import bdns

orgs = bdns.organos_cv()  # 599 órganos (A 126, L 462, O 11)
for c in bdns.concesiones("2024-01-01", "2024-01-31", orgs):
    ...
bdns.convocatoria_detalle("695309")["concesion_directa"]
```

## Ayudas concedidas por la Generalitat: GVA Oberta (`ingest/gva_subvenciones.py`)

- **Datasets:** `eco-gvo-subv-AAAA` en dadesobertes.gva.es, publicados desde 2022 (no hay 2019–2021). Hay un CSV por mes de concesión, de hasta unos 400 MB; se reducen a parquet en `data/raw/gva_subv/`.
- **Almacén:** `warehouse.build --solo subvenciones_gva` crea la tabla `subvenciones_gva`, con 2,1 millones de concesiones entre enero de 2022 y octubre de 2026.
- **Qué añade a la BDNS:**
  - `pagado`, `reintegros` y `devoluciones` por concesión;
  - conselleria, centro gestor, programa y línea presupuestaria;
  - la marca `partido_politico`;
  - `cod_bdns`, que permite casar con la BDNS. Solo 842 filas no lo tienen, casi todas de 2026.

| Año | Concesiones | Concedido (M€) | Pagado (M€) | Reintegros (M€) | Directas (M€) |
|---|---|---|---|---|---|
| 2022 | 495.791 | 3.943 | 3.293 | 5,0 | 1.873 |
| 2023 | 270.119 | 3.730 | 2.142 | 5,2 | 2.163 |
| 2024 | 524.496 | 3.610 | 2.869 | 2,5 | 2.186 |
| 2025 | 642.193 | 5.108 | 3.548 | 3,3 | 3.562 |
| 2026 (a oct.) | 179.566 | 1.916 | 277 | 0,0 | 1.271 |

- **Primeras observaciones:**
  - Las concesiones directas pasan de unos 1.900 M€ en 2022 a 3.562 M€ en 2025. Hay que separar las ayudas DANA antes de interpretarlo.
  - El importe pagado de 2023 es solo el 57 % de lo concedido. Hay que revisar por convocatoria si son plurianuales o ayudas no ejecutadas.
- **Partidos políticos:** las únicas ayudas marcadas son las de funcionamiento y gastos electorales de los grupos con representación en las Corts. Están regladas por ley, así que son contexto, no indicador.
- **Pendiente:** cuando termine la descarga de la BDNS, casar por `cod_bdns` y NIF para detectar concesiones de la GVA que no se publicaron en la BDNS (art. 20 LGS) y diferencias de importe.

## Cobertura temporal de la BDNS y cruce con GVA Oberta (dic. 2026)

**Ventana de publicidad.** La API de la BDNS solo devuelve concesiones de los últimos cuatro años: la publicidad de las concesiones está limitada en el tiempo (RD 130/2019). La descarga completa tiene 1.391.533 concesiones de la CV, y todas son de enero de 2022 en adelante. Para subvenciones, la **línea base es por tanto enero de 2022 – junio de 2023** (18 meses), y las comparaciones deben hacerse por mes. Los años 2019–2021 no se pueden recuperar de la BDNS. Para la GVA tampoco ayuda GVA Oberta, que solo publica desde 2022.

**Cruce GVA Oberta ↔ BDNS por código de convocatoria** (concesiones hasta junio de 2026):

| | Convocatorias | Importe en GVA Oberta (M€) |
|---|---|---|
| Con concesiones en la BDNS | 4.212 | 17.326 (16.754 en la BDNS) |
| Convocatoria en la BDNS, sin concesiones publicadas | 165 | 388 |
| Ni siquiera la convocatoria en la BDNS | 13 | 50 |

- **Verificación:** he consultado la API de la BDNS directamente para las convocatorias más grandes (795163, 800888, 659035) y devuelve 0 concesiones. No es un fallo de la descarga.
- **153 de esas 178 convocatorias (437 M€) son solo de personas físicas.**
  - Ejemplos: ayudas DANA a particulares (Decreto 163/2024, 203 M€), Bono Viaje y ayudas a personas desplazadas.
  - No publicar concesiones a personas físicas está permitido cuando afecta a su intimidad o seguridad (art. 20.8.b LGS), así que no es un indicio.
- **Quedan 25 convocatorias con personas jurídicas, por solo 1,0 M€.** Es un fallo menor de publicidad (art. 20 LGS).

**Cambios en los indicadores:**
- `publicacion_tardia` ya no cuenta los programas masivos (PAC del AVFGA, bonos, DANA). Antes eran 412.000 alertas: el 80 % de las tardías eran comunicaciones en bloque de la PAC.
- Recuento por periodo, en alertas por mes:

| Indicador | Línea base (18 meses) | Estudio (41 meses) |
|---|---|---|
| `directa_no_nominativa` | 14.043 (780 al mes) | 53.148 (1.296 al mes) |
| `beneficiario_recurrente_directa` | 4.482 (249 al mes) | 22.070 (538 al mes) |
| `publicacion_tardia` | 14.530 (807 al mes) | 29.368 (716 al mes) |
| `entidad_reciente_subvencion` (fundaciones y asociaciones) | 83 | 246 |
