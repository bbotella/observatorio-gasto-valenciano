# Actualización automática y publicación

Tres workflows de GitHub Actions mantienen el portal al día:

| Workflow | Cuándo | Qué hace |
|---|---|---|
| `publicar.yml` (Publicar web) | Al cambiar `site/` en `main`, a mano o llamado por los otros dos | Construye el portal y lo publica en GitHub Pages |
| `actualizar.yml` (Actualizar datos) | Lunes y jueves, 03:17 UTC, o a mano | Descarga lo nuevo, reconstruye almacén e indicadores, sube `site/src/data` a `main` y publica |
| `carga_inicial.yml` (Carga inicial de datos) | A mano, una vez | Descarga el histórico completo en paralelo y deja los datos en la caché |

`ci.yml` sigue ejecutando ruff y pytest en cada push y pull request.

## Puesta en marcha

1. Subir el repositorio a GitHub.
2. En *Settings → Pages*, elegir **GitHub Actions** como origen.
3. En *Settings → Actions → General*, dar a `GITHUB_TOKEN` permiso de **lectura y escritura**, porque «Actualizar datos» hace commit en `main`. Si `main` está protegida, permitir el push a GitHub Actions o publicar los datos en otra rama.
4. Lanzar **Carga inicial de datos** desde la pestaña *Actions*. Tarda varias horas: 8 trabajos de PLACSP (uno por año) y uno por fuente, en paralelo. Al terminar lanza una actualización y publica la web.

Para publicar la web por primera vez sin datos nuevos basta con lanzar **Publicar web**: los ficheros de `site/src/data` ya están en el repositorio.

## Dónde se guardan los datos

- **Datos brutos** (`data/raw`, unos 3 GB sin comprimir): solo en la **caché de GitHub Actions**, con clave `raw-<id de ejecución>`. Cada ejecución restaura la última y guarda una nueva, y GitHub borra las antiguas cuando se superan los 10 GB. La caché no es descargable públicamente. Esto importa porque los datos brutos contienen datos personales publicados por las fuentes oficiales: nombres y DNI de beneficiarios de ayudas, administradores en el BORME y adjudicatarios que son personas físicas. Se excluyen los ZIP de PLACSP.
- **Caducidad:** GitHub borra una caché que lleva 7 días sin usarse. Por eso la actualización corre dos veces por semana. Si se pierde la caché, «Actualizar datos» falla con un aviso y hay que volver a lanzar la carga inicial.
- **Artefactos de la carga inicial:** los trabajos paralelos se pasan los datos como artefactos con **1 día de retención**.
- **Repositorio:** solo los ficheros del portal (`site/src/data`), que contienen únicamente agregados y personas jurídicas.
- **Almacén DuckDB:** se reconstruye en cada ejecución y no se guarda.

## Qué descarga cada ejecución (`pipeline/actualizar.py`)

| Fuente | Cada ejecución | Además |
|---|---|---|
| PLACSP | Mes en curso y dos anteriores (rehace el anterior, que se descargó incompleto) | |
| BDNS | Concesiones y convocatorias de los dos últimos meses, detalles nuevos | |
| BORME | Días posteriores al último descargado | |
| TED | Los tres últimos meses | |
| GVA Oberta: subvenciones | Meses nuevos y los dos últimos | |
| GVA Oberta: REGCON y REGIA | Año en curso y contratos DANA | Se regenera el REGCON completo desde los CSV |
| Ejecución presupuestaria GVA (NEFIS) | El año en curso se vuelve a descargar | |
| Normativa (BOE, DOGV) y decretos DANA | Todo (es pequeño) | |
| Hacienda (CONPREL) | | En la primera ejecución de cada mes: ejercicios nuevos |
| Sindicatura (control interno) | | En la primera ejecución de cada mes |
| Registros de fundaciones, asociaciones y cooperativas | | En la primera ejecución de cada mes |
| Elecciones | | Solo en la carga completa |

Si una fuente falla, las demás siguen y se construye con lo que haya. El workflow termina en rojo para avisar, pero publica igualmente.

Desde la línea de comandos:

```sh
uv run python -m pipeline.actualizar                     # actualización semanal
uv run python -m pipeline.actualizar --fuentes bdns ted  # solo algunas fuentes
uv run python -m pipeline.actualizar --completo          # todo el histórico (horas)
```

En local, las liquidaciones de Hacienda necesitan `mdbtools` (`brew install mdbtools`).

## Límites conocidos

- **Duración:** en local, la actualización semanal tarda unos 4 minutos (prueba del 11-12-2026: las descargas 3 minutos, almacén e indicadores 1 minuto). En Actions será algo más lenta, sobre todo al restaurar y guardar la caché. El límite de un trabajo es de 6 horas.
- **Coste:** en repositorios públicos los minutos de Actions son gratuitos. En uno privado cuentan para la cuota del plan, y GitHub Pages necesita un plan de pago.
