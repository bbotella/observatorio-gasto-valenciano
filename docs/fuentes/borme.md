# Empresas: BORME (Boletín Oficial del Registro Mercantil)

Módulo: `ingest/borme.py` · Tests: `tests/test_borme.py` · Fixtures: `tests/fixtures/borme/`

## Acceso

API de datos abiertos del BOE, sin clave.

1. **Sumario diario**: `GET https://www.boe.es/datosabiertos/api/borme/sumario/AAAAMMDD`
   con cabecera `Accept: application/json` (o `application/xml`). Días sin boletín
   (fines de semana y festivos) → HTTP 404 con cuerpo XML `<code>404</code>`.
   Estructura: `data.sumario.diario[].seccion[]` con `codigo`:
   - `A` — Sección primera, *Actos inscritos*: un `item` por provincia
     (`BORME-A-AAAA-NNN-PP`, PP = código INE: **03 Alicante, 12 Castellón, 46 Valencia**),
     con `url_pdf.texto`, `url_html` y `url_xml`.
   - `B` — Otros actos publicados en el Registro Mercantil.
   - `C` — Sección segunda, anuncios y avisos legales (convocatorias de juntas, fusiones...).
2. **Documento de actos (texto estructurado)**:
   `GET https://www.boe.es/diario_borme/xml.php?id=BORME-A-2024-196-46` (sin cabecera).
   Disponible al menos desde 2019. **No es necesario parsear el PDF** (no se añade pypdf).

```xml
<texto>
  <p class="articulo">431209 - SATELITE VEHICLE SL.</p>
  <p class="parrafo">Ceses/Dimisiones. Adm. Unico: VICENTE GOMEZ LAURA CARMEN.
     Nombramientos. Adm. Unico: VERDU LIDON RAUL.  Datos registrales. S 8 , H A 185749,
     I/A 4 ( 3.10.24).</p>
```

Volumen de referencia: 190–400 inscripciones/día en la CV (semana 7–11 oct 2024: 1.323).

## Campos extraídos (`parse_documento`)

Por inscripción:

| Campo | Origen |
|---|---|
| `fecha_borme`, `documento`, `provincia` | metadatos del documento |
| `num_anuncio`, `empresa` | `<p class="articulo">NNN - DENOMINACIÓN.</p>` |
| `hoja_registral` | "H V 85280" en *Datos registrales* (letra del registro + número) |
| `datos_registrales`, `fecha_inscripcion` | tomo/folio/sección/hoja, inscripción y fecha "( 3.10.24)" |
| `actos[]` | `{tipo, texto, cargos?}` por cada acto inscrito |
| `tipos_acto` | lista de tipos |
| `constitucion` | `comienzo_operaciones`, `objeto_social`, `domicilio`, `capital` |
| `nombramientos[]` | `{cargo, nombre}` de *Nombramientos* y *Reelecciones* |
| `ceses[]` | `{cargo, nombre}` de *Ceses/Dimisiones*, *Revocaciones*, *Cancelaciones de oficio* |

Tipos de acto reconocidos (lista `ACTOS`): Constitución, Nombramientos, Ceses/Dimisiones,
Revocaciones, Reelecciones, Declaración/Pérdida de unipersonalidad, Socio único,
Cambio de domicilio/objeto/denominación social, Ampliación/Reducción de capital,
Modificaciones estatutarias, Disolución, Extinción, Fusión, Escisión, Transformación,
Situación concursal, Reapertura/Cierre de hoja registral, Otros conceptos, Fe de erratas...

Cargos observados: `Adm. Unico`, `Adm. Solid.`, `Adm. Mancom.`, `Consejero`, `Presidente`,
`Secretario`, `Vicepresid.`, `Con.Delegado`, `Cons.Del.Sol`, `Apoderado`, `Apo.Sol.`,
`Apo.Manc.`, `Apo.Man.Soli`, `LiqUnico`, `LiqSolid`, `Liquidador`, `Auditor`, `Aud.Supl.`,
`Aud.C.Con.`, `SecreNoConsj`, `Soc.Prof.`. Los nombres de personas físicas aparecen como
"APELLIDO1 APELLIDO2 NOMBRE"; varios titulares del mismo cargo se separan con `;`.
Un administrador puede ser una persona jurídica (p. ej. "GESTOMAN SL").

## Limitaciones

- **Sin NIF/CIF**: el BORME no publica el NIF de las sociedades ni el DNI de las personas.
  El cruce con BDNS/contratación (que sí traen NIF del adjudicatario/beneficiario) debe
  hacerse por **denominación social normalizada** (quitar puntuación, unificar
  "SOCIEDAD LIMITADA"/"SL", acentos) + provincia, con riesgo de homónimos y de cambios de
  denominación (acto "Cambio de denominación social": enlazar ambos nombres por
  `hoja_registral`).
- **`hoja_registral` es el mejor identificador estable** disponible, pero sólo es único
  dentro del registro mercantil provincial (la letra: V Valencia, A Alicante,
  CS Castellón); cambia si la sociedad traslada su domicilio a otra provincia.
- **Personas físicas sin identificador**: los homónimos ("GARCIA GARCIA JOSE") son
  frecuentes; para redes de administradores conviene exigir coincidencia de nombre completo
  y contexto (empresas vinculadas, provincia).
- El parser es heurístico (texto libre): objetos sociales largos con puntos pueden
  truncarse; algunos actos poco frecuentes quedan sin clasificar (texto conservado en
  `texto`). Las sociedades con domicilio fuera de la CV que contratan en la CV no
  aparecen en los documentos 03/12/46: para ellas hay que descargar todas las provincias
  (`provincias=None`).
- Sólo se publica el acto inscrito; no el accionariado (salvo socio único).

## Licencia

Datos del BOE: reutilización libre con cita de la fuente y sin desnaturalizar el contenido
(Aviso legal del BOE, Ley 37/2007 y RD 1495/2011): <https://www.boe.es/informacion/aviso_legal/>.
Los datos personales de administradores son públicos en el BORME, pero su tratamiento
masivo está sujeto al RGPD (finalidad legítima, minimización).

## Uso

```bash
uv run python -m ingest.borme 2024-10-07 2024-10-11    # -> data/raw/borme/AAAA/AAAAMMDD.jsonl
```

```python
from ingest import borme
docs = borme.documentos_dia("2024-10-10")              # enlaces sección A de 03, 12, 46
meta, ins = borme.parse_documento(borme.documento_xml(docs[0]["identificador"]))
```
