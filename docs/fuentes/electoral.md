# Contexto político: partido gobernante y elecciones locales

Módulo: `ingest/electoral.py` (`uv run python -m ingest.electoral`). Tests: `tests/test_electoral.py`.
Gobiernos supramunicipales (Consell y diputaciones): `config/gobiernos.yaml`, curado a mano.

## Fuentes

### Partido gobernante al inicio de la legislatura (ICV / Argos) — ficha F2

- Dataset: https://dadesobertes.gva.es/dataset/mapa-electoral-municipal-de-la-comunitat-valenciana-partidos-gobernantes-al-inicio-legislatura (CC-BY).
- Descarga: WFS `https://terramapas.icv.gva.es/2001_PartidoGobernante`, capa `PartidoGobernante.WFS`, `outputformat=csv`. Es una sola capa con todas las legislaturas (`p_1979` … `p_2023`) para los 542 municipios. Las capas `ms:PartidoGobernanteAAAA` contienen los mismos campos. Se guarda sin geometría en `data/raw/electoral/icv_partido_gobernante_wfs.csv`.
- **Códigos de partido.** No aparecen ni en el dataset, ni en los metadatos WFS/WMS, ni en la leyenda (la leyenda es solo una imagen con PSOE, COMPROMÍS, PP, Cs, EUPV y OTROS). Están en la **plantilla HTML del `GetFeatureInfo`** del WMS (`info_format=text/html`), que traduce el código con un `switch` de JavaScript:

  | código | partido | familia |
  |---|---|---|
  | 10 | COMPROMÍS | Compromís |
  | 11 | EUPV | EUPV/Podem |
  | 12 | PP | PP |
  | 13 | PSOE | PSOE/PSPV |
  | 16 | OTROS | Otros/locales |
  | 921 | Cs | Cs |
  | 1156 | *(no figura)* → **VOX, inferido** | Vox |

  - El 921 (Cs) se ha contrastado con los resultados. En los 24 casos de 2015-2023 hay lista de Cs con concejales, y suele ser la más votada (p. ej. Cofrentes y Llanera de Ranes).
  - El 1156 aparece una sola vez: Nàquera, 2023. No está en la plantilla. Se asigna a Vox porque Vox fue la lista más votada (4 de 13 concejales).
- Limitación: es el partido **al inicio** de la legislatura. No recoge mociones de censura ni cambios posteriores de alcalde. Entre 1979 y 1991 faltan entre 3 y 8 municipios (aún no existían o no hay dato).

### Resultados de elecciones locales por mesa (GVA) — ficha F3

- `pre-result-elec-local-2015` y `-2019`: CSV con separador `;`, una fila por mesa y candidatura. Los datos de la mesa (censo, votantes, válidos, blancos, nulos) se repiten en cada fila.
- `pre-result-elec-local-2023`: ODS con tres hojas: `Datos_Comunes_Mesas`, `Votos_Candidaturas_Mesas` y `Candidaturas`. Esta última da la agrupación o coalición de cada candidatura. Se lee en streaming sobre `content.xml` con lxml, sin dependencias nuevas.
- **No incluyen concejales.** Se calculan:
  - Tamaño del pleno: escala del art. 179.1 LOREG. Se usa la población oficial del padrón INE a 1 de enero del año anterior a la elección: tablas 2856, 2865 y 2903 de la API `servicios.ine.es/wstempus`.
  - Reparto: D'Hondt (art. 180 LOREG) con barrera del 5 % de los votos válidos (los válidos incluyen los blancos). Los empates de cociente se resuelven por votos totales.
  - En municipios de **≤ 250 habitantes** se vota con listas abiertas (art. 184 LOREG) y los "votos" por candidatura son sumas de votos a candidatos (pueden superar a los válidos). Allí el reparto es solo aproximado y se marca `metodo_concejales = aprox_listas_abiertas` (unos 85 municipios por elección).
- Los resultados anteriores (1987-2011) también están en dadesobertes con el mismo formato CSV. No se procesan.

## Salidas (`data/raw/electoral/`)

### `locales.csv` — municipio × elección × candidatura (2015, 2019, 2023)

`anio, cod_ine, municipio, provincia, poblacion, concejales_total, censo, votantes, participacion_pct, validos, blancos, nulos, n_mesas, siglas, candidatura, agrupacion, familia, votos, pct_validos, concejales, metodo_concejales`

### `partido_gobernante.csv` — municipio × legislatura (1979-2023)

| columna | significado |
|---|---|
| `codigo_icv`, `partido_gobernante`, `familia_gobernante` | partido del alcalde al inicio de la legislatura (ICV) |
| `partido_anterior`, `cambio_partido` | partido en la legislatura anterior y si cambió (en 2023 = cambio 2019→2023) |
| `candidatura_gobernante` | lista concreta del alcalde, **inferida**: la de su familia con más concejales. Con código "OTROS", la mayor lista local u "otros" |
| `concejales_gobernante`, `concejales_total` | concejales calculados (solo 2015, 2019 y 2023) |
| `mayoria_absoluta` | la lista del alcalde tiene por sí sola la mitad más uno |
| `margen_mayoria` | concejales del gobernante − mayoría absoluta (negativo = depende de otros grupos) |
| `margen_segundo` | concejales del gobernante − concejales de la segunda lista |
| `lista_mas_votada`, `familia_mas_votada`, `gobierna_mas_votada` | si gobierna la lista más votada |

Familias normalizadas: PP, PSOE/PSPV, Compromís, Vox, Cs, EUPV/Podem, Independientes/locales y Otros (minoritarios autonómicos o estatales: UPyD, PACMA, Ens Uneix, UCIN, España 2000…). En el código ICV, "OTROS" agrupa locales y otros, como `Otros/locales`. Las coaliciones Compromís–EUPV cuentan como Compromís, igual que en el ICV. Las listas locales "Ciutadans per X" o "Sí se puede X" cuentan como locales, no como Cs ni como Podemos.

## Alcaldías y escrutinio oficial que se muestran en el portal

[Alcaldías por legislatura](https://bbotella.github.io/observatorio-gasto-valenciano/cargos#alcaldias) distingue el partido que ocupaba la alcaldía al constituirse la corporación del resultado electoral. La capa del ICV proporciona las columnas completas `p_AAAA` desde 2015. Se usan todas las disponibles y se comprueba que cada una cubra el censo municipal. Si se publica una nueva legislatura, la ficha de cada ayuntamiento utiliza la más reciente. Una sigla desconocida queda sin asignar. La comparación histórica entre 2019 y 2023 sigue acotada a esas dos elecciones.

Las [actas de la Junta Electoral Central](../../data/semillas/electoral/escrutinio.json) permiten comprobar las cifras de 542 municipios en dos elecciones. Se conserva el número de página del PDF, la cifra de electos por candidatura y los totales del escrutinio. El portal agrega los electos sin publicar nombres. El padrón de referencia es el del 1 de enero del año anterior.

| Elección | Alicante | Castellón | Valencia |
|---|---|---|---|
| 2019 | [BOE-A-2019-10021](https://www.boe.es/boe/dias/2019/07/05/pdfs/BOE-A-2019-10021.pdf) | [BOE-A-2019-11388](https://www.boe.es/boe/dias/2019/08/02/pdfs/BOE-A-2019-11388.pdf) | [BOE-A-2019-13900](https://www.boe.es/boe/dias/2019/09/30/pdfs/BOE-A-2019-13900.pdf) |
| 2023 | [BOE-A-2023-16886](https://www.boe.es/boe/dias/2023/07/21/pdfs/BOE-A-2023-16886.pdf) | [BOE-A-2023-19490](https://www.boe.es/boe/dias/2023/09/15/pdfs/BOE-A-2023-19490.pdf) | [BOE-A-2023-22387](https://www.boe.es/boe/dias/2023/11/01/pdfs/BOE-A-2023-22387.pdf) |

- En 1.064 casos coinciden censo, votantes, votos en blanco, válidos y nulos en el BOE y las mesas de Dades Obertes. En 19 hay diferencias. Se conservan las dos lecturas.
- En la Granja de la Costera se [anuló la votación de 2019](https://www.boe.es/boe/dias/2019/09/30/pdfs/BOE-A-2019-13900.pdf#page=174). La [votación parcial](https://www.boe.es/boe/dias/2020/01/20/pdfs/BOE-A-2020-847.pdf#page=45) se muestra aparte, con una advertencia sobre los totales que no cuadran en la propia publicación.
- Hay seis casos en que el número de electos es inferior al que indica la escala de población. Se trata de Els Poblets y Olocau del Rey en 2019, Matet y Villores en 2023 y Fuente la Reina en ambas elecciones. La comparación no explica por qué quedaron menos puestos cubiertos.

Para verificar la transcripción, guardar los originales con los nombres del inventario en `data/raw/manual/electoral/` y ejecutar `uv run python -m ingest.actas`. De las 1.084 fichas, 949 se cotejan con el texto extraído. Las 135 de Castellón de 2023 se revisaron visualmente y se valida la huella de su PDF. Las [pruebas](../../tests/test_alcaldias.py) comprueban la cobertura, las excepciones documentadas y la lectura de nuevas columnas.

## Validación

- Contra concejales oficiales conocidos (`CASOS_CONOCIDOS`, comprobados en cada ejecución):
  - València 2023: PP 13, Compromís 9, PSPV 7, Vox 4.
  - València 2019: Compromís 10, PP 8, PSPV 7, Cs 6, Vox 2.
  - Alicante 2019: PP 9, PSOE 9, Cs 5, Compromís 2, Podem-EU 2, Vox 2.
- Coherencia con el ICV: de las 1.087 listas con mayoría absoluta calculada (2015-2023), 1.073 coinciden con el partido gobernante del ICV. De las 14 restantes, 8 son municipios de listas abiertas, donde el D'Hondt no aplica. Las demás son casos ambiguos: listas mixtas como "Socialistes de Quartell: Compromís Municipal", locales afines como Gent d'Ador, o posibles errores de la fuente.
- Con resultados, a 4 de las 1.626 combinaciones municipio-legislatura (2015-2023) no se les puede asignar la lista del alcalde, porque el ICV marca un partido que no se presentó con esa marca. Por ejemplo, Compromís en Segart y Algar de Palància en 2019, donde solo concurrió "Junts per …".

## Pendiente

- Cambios de alcalde a mitad de legislatura (mociones de censura): Registro de Entidades Locales (F29) o BOP.
- Nombres de alcaldes y concejales: Infoelectoral (F30), bloqueado por WAF desde este entorno.
