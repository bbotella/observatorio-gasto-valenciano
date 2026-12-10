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
orgs = bdns.organos_cv()                          # 599 órganos (A 126, L 462, O 11)
for c in bdns.concesiones("2024-01-01", "2024-01-31", orgs): ...
bdns.convocatoria_detalle("695309")["concesion_directa"]
```
