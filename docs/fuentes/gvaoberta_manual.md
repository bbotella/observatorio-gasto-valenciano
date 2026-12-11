# GVA Oberta: datos descargados a mano

GVA Oberta (`gvaoberta.gva.es`) veta en su robots.txt a los agentes de IA. Las secciones que solo están allí las descarga una persona siguiendo `docs/descarga_manual_gvaoberta.md`. Después, `ingest/ordenar_manual.py` las copia al proyecto, en `data/raw/manual/gvaoberta/` (5,9 GB, no se versionan):

```
uv run python -m ingest.ordenar_manual ~/Downloads/gvaoberta_direct_links
```

Estructura resultante:
- `agenda/`;
- `convenios/`, con los anexos en `convenios/documentos/regc_doc_<id>.<ext>`;
- `compatibilidades/<año>/T<trimestre>_…`;
- `retribuciones/<tipo>/`;
- `encargos/<año>/`;
- `_descarga/`, con las notas y la lista de enlaces de la descarga;
- `indice.csv`: nombre original, tipo, bytes, sha256 y duplicados (1.622 ficheros son copias idénticas de otro, sobre todo anexos de convenios repetidos).

La extensión se deduce del contenido cuando falta. `ingest/gvaoberta_manual.py` lee estos ficheros sin acceder a la red.

## Descargado el 11-12-2026

| Sección | Contenido | Uso |
|---|---|---|
| Agenda de altos cargos (`agenda/agenda.jsonl`) | 107.537 actos de 281 titulares, de jul. 2023 a dic. 2026: fecha, titular, cargo, conselleria, título y lugar | `agenda_altos_cargos`; cruce con empresas en `analysis/agenda.py` |
| Registro de convenios (`convenios/detalle.jsonl` y anexos) | 10.198 convenios (2014–2026), 4.225 M€; ficha en texto con fechas, objeto, importe, materias y entidades firmantes | `convenios_gva` y `convenios_gva_partes` |
| Compatibilidades (`compatibilidades/`) | 43 listados trimestrales (RTF, XLS, DOCX, ODT y PDF) | `ingest/compatibilidades.py` → `compatibilidades` (1.397 autorizaciones); cruce interno con contratistas en `analysis/compatibilidades.py` (no se publica: identificaría a empleados) |
| Retribuciones (`retribuciones/`) | 299 documentos (alta dirección de sanidad y otros) | `ingest/retribuciones.py` → `retribuciones_puestos` y `retribuciones_nombramientos`; en el portal: Contexto político → Retribuciones (sin nombres) |
| Encargos a medios propios (`encargos/`) | 26 PDF de 2019–2023 | `data/raw/gvaoberta_proc/encargos.parquet` (`ingest/encargos.py`); ver `encargos.md` |

**No descargado:** pagos de la Generalitat, organigrama, publicidad institucional, obsequios y viajes, contratos-programa. Hay 2.572 convenios sin número de registro en la ficha y unos cientos de anexos que daban error 404 (`convenios/fallidos.txt`).

## Agenda ↔ empresas (`analysis/agenda.py`)

1. **Empresas:** se buscan en los títulos de los actos las sociedades anónimas y limitadas (NIF A o B) que han contratado o recibido ayudas de la Generalitat por al menos 50.000 €.
   - Se compara su denominación sin forma jurídica con los grupos de 1 a 6 palabras del título.
   - Se descartan las sociedades públicas y las denominaciones sin ninguna palabra distintiva: no cuentan las palabras que aparecen en más del 0,2 % de los títulos, los apellidos frecuentes en el BORME ni los nombres de municipios.
   - Resultado: 920 actos con 315 empresas.
2. **Gasto posterior:** contratos del REGCON y ayudas de GVA Oberta de la **misma conselleria** en los 365 días siguientes.
   - Se marcan los no competitivos: negociado, emergencia, adjudicación directa o menor.
   - 57 empresas tienen contratos posteriores.
   - Los grandes proveedores sanitarios dominan por número de contratos, sin que eso implique relación con la reunión.
3. **Portal:** Contexto político → «Agenda de los altos cargos y empresas».
