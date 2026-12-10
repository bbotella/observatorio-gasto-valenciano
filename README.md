# Observatorio del gasto público de la Comunitat Valenciana

Recopila, normaliza y analiza los datos públicos de presupuestos, contratos y subvenciones de la
Generalitat Valenciana, las diputaciones de Alicante, Castellón y Valencia y los 542 ayuntamientos
de la Comunitat, junto con la legislación aplicable, para calcular **indicadores de riesgo** en el
gasto público y publicarlos en un portal estático.

> Los indicadores señalan patrones que merecen revisión; **no** constituyen prueba ni acusación de
> irregularidad. Cada alerta enlaza al registro original y a la norma en que se basa.

## Periodos
- Línea base: 2019-01-01 → 2023-06-30
- Estudio: desde 2023-07-01 (`config/periodos.yaml`)

## Estructura
| Carpeta | Contenido |
|---|---|
| `ingest/` | Descarga de cada fuente (PLACSP, Hacienda EELL, GVA, BDNS, BORME…) |
| `normalize/` | Esquemas comunes y resolución de entidades |
| `legal/` | Corpus legislativo (BOE/DOGV) troceado por artículos |
| `warehouse/` | Construcción del almacén DuckDB |
| `analysis/` | Indicadores de riesgo, puntuación, anomalías, redes |
| `site/` | Portal (Observable Framework) |
| `docs/fuentes/` | Documentación de cada fuente: URLs, campos, licencia, limitaciones |

## Uso
```sh
uv sync
uv run pytest
```
