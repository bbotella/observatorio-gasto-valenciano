# Sindicatura de Comptes: control interno de las entidades locales

Módulo: `ingest/sindicatura_control.py` · Tests: `tests/test_sindicatura_control.py` ·
Fixtures: `tests/fixtures/sindicatura/` · CLI: `uv run python -m ingest.sindicatura_control`

## Fuente

La Sindicatura de Comptes de la Comunitat Valenciana (OCEX autonómico) publica cada año un
informe de fiscalización sobre el control interno de las entidades locales. Lo elabora con la
información que las intervenciones locales remiten a la Plataforma de Rendición de Cuentas
(Tribunal de Cuentas y OCEX). El listado está en https://www.sindicom.gva.es/va/informes
(paginado con `?page=N`). `descubrir_informes()` lo recorre y, si aparece un ejercicio nuevo,
lo añade a los informes conocidos (`INFORMES`).

| Informe (periodo) | Publicado | PDF |
|---|---|---|
| 2017-2018 ("acords i resolucions contraris a advertiments...") | 2020-03 | `/public/Attachment/2020/3/definitiu_informe-2018_advertiments_2017-2018_2_signed.pdf` |
| 2019-2020 | 2022-03 | `/public/Attachment/2022/3/Informe_fiscalitzacio_exercici_control_intern_entitats_locals_Exercicis_2019-2020_VAL_signat.pdf` |
| 2021 | 2023-01 | `/public/Attachment/2023/1/Informe_fiscalitzacio_control_intern_EELL_2021_val_signat.pdf` |
| 2022 | 2024-02 | `/public/Attachment/2024/2/Informe_fiscalitzacio_control_intern_EELL_2022_val_signat.pdf` |
| 2023 | 2025-02 | `/public/Attachment/2025/2/informe_fiscalitzacio_exercici_control_intern_entitats_locals_2023_val_signat.pdf` |
| 2024 | 2026-02 | `/public/Attachment/2026/2/informe_fiscalitzacio_exercici_control_intern_eell_2024_val_signat.pdf` |

Hay informes anteriores (ejercicios 2015 y 2016) con otro formato que no se procesan. También
hay informes sobre ayuntamientos concretos (ejercicios 2017-2019) y sobre el "entorno de
control" de los mayores de 50.000 habitantes (2019-2021), que tampoco se procesan.

**Ejercicios cubiertos: 2017 a 2024** (8 ejercicios). Los PDF se guardan en
`data/raw/sindicatura/`.

## Qué se extrae

1. **Annex I** (I.1 e I.2 en los informes bienales). Es la relación de entidades que
   rindieron la información de control interno: tipo de entidad, denominación, provincia,
   fecha de registro (o de 1.ª remisión), si se rindió en plazo y tres indicadores Sí/No:
   - **ACO**: acuerdos contrarios a reparos u objeciones de la Intervención (en los informes
     antiguos, "acords contraris a advertiments");
   - **OFP**: expedientes con omisión de la fiscalización previa;
   - **AI**: anomalías en la gestión de ingresos.

   **Ojo**: en los informes 2017-2018 y 2019-2020 las columnas son de *certificación
   negativa* (Sí = no hay hechos que comunicar). El parser lo detecta por la cabecera e
   invierte el sentido, de modo que en el CSV `aco = True` significa siempre "la entidad
   comunicó ACO".
2. **Annex II** de los informes 2023 y 2024: entidades que no rindieron en algún ejercicio
   del quinquenio (`NR`). Genera filas con `rinde = False`. Para cada ejercicio se usa el
   primer informe cuyo Annex II lo cubre, es decir, el más próximo a la fecha de rendición:
   el de 2023 cubre 2019-2023 y el de 2024 cubre 2024. En los informes 2021 y 2022, el
   Annex II es otra cosa (entidades que aplican indebidamente el régimen simplificado) y no
   se procesa.
3. **Cuadros de la muestra** ("... de les entitats de la mostra"): número e importe (euros)
   de ACO, OFP y AI de las 10 a 15 entidades analizadas en detalle cada año. **Es la única
   cifra por entidad que publica la Sindicatura.** Para el resto, el anexo solo da el
   indicador Sí/No. Los informes 2021, 2022 y 2023 no tienen cuadro de AI de la muestra, y
   en esos años `n_ai` e `importe_ai` quedan nulos. El informe 2017-2018 suma los dos
   ejercicios en sus cuadros de la muestra, así que no se usan.

### Lectura del PDF

Se usa `pdftotext` de poppler (`brew install poppler`). Hay un problema con los nombres
largos de mancomunidades: el nombre ocupa 2 o 3 líneas y cada informe alinea la celda de
forma distinta. En 2019-2020 los datos van en la línea superior, en 2021-2022 en la
central, y en el Annex II de 2024 en la inferior, con el rótulo de tipo en la central. Además,
la celda puede continuar en la página siguiente. Por eso los anexos se leen con
`-bbox-layout` (palabras con coordenadas) y se asignan los trozos de nombre a cada fila de
datos así:

- son fijas la línea de datos y la del rótulo de tipo;
- las líneas libres entre dos filas se reparten por programación dinámica. El criterio es
  que cada celda quede centrada en su rótulo, que el corte coincida con el mayor hueco
  vertical y que ningún nombre empiece o acabe en un conector ("de", "i", "la"...).

Los cuadros de la muestra se leen con `-layout`.

## Salidas

### `data/raw/sindicatura/control_intern.csv`

Una fila por entidad y ejercicio (4.549 filas).

| Columna | Descripción |
|---|---|
| `ejercicio` | año al que se refiere la información |
| `entidad_nombre` | denominación tal como figura en el informe (en valenciano) |
| `provincia` | Alacant / Castelló / València |
| `tipo_entidad` | `ayuntamiento`, `diputacion`, `mancomunidad`, `entidad_menor`, `area_metropolitana` |
| `n_aco`, `importe_aco` | nº e importe (€) de acuerdos contrarios a reparos (solo entidades de la muestra) |
| `n_ofp`, `importe_ofp` | ídem, expedientes con omisión de fiscalización previa |
| `n_ai`, `importe_ai` | ídem, anomalías de ingresos |
| `rinde` | `True`: está en el Annex I; `False`: figura como `NR` en el Annex II |
| `fuente_url`, `pagina` | PDF y página (1 = primera del PDF) de donde sale la fila |
| `aco`, `ofp`, `ai` | indicador Sí/No del Annex I ya normalizado (nulo si no rinde) |
| `en_plazo` | rindió dentro del plazo legal (30 de abril del año siguiente) |
| `fecha_registro` | fecha de registro o de 1.ª remisión, tal cual (formatos varían por año) |
| `en_muestra` | la entidad aparece en los cuadros de la muestra de ese ejercicio |
| `informe` | periodo del informe de origen (`2019-2020`, `2024`...) |
| `codigo_ine` | código INE de 5 dígitos (solo ayuntamientos). Al leerlo hay que forzar el tipo a texto para no perder el cero inicial |

Para las entidades de la muestra, `n_*` vale 0 si el cuadro existe y la entidad no aparece en
él. Para las demás entidades, `n_*` es nulo.

### `data/raw/sindicatura/control_intern_validacion.csv`

Una fila por ejercicio. Para entidades que rinden, en plazo, con ACO, con OFP y con AI
compara tres cifras: el valor parseado, la fila "Total general" del anexo y el cuerpo del
informe (`REFERENCIA`, transcrito de los cuadros "per tipus d'entitat"; un script comprobó que
cada cifra aparece en el texto). También incluye las sumas de los cuadros de la muestra
frente a su fila Total.

Resultado de la última ejecución: **todo cuadra** (entidades, ACO, OFP y AI en los 8
ejercicios; muestra en 2019-2024). La única discrepancia es la fila Total del Annex I de
2021: da 443 entidades en plazo, pero el parseo y el cuadro 1 del cuerpo dan 450. Es un
error del propio informe.

| Ejercicio | Rinden | No rinden (Annex II) | Con ACO | Nº ACO | Importe ACO | Con OFP | Con AI |
|---|---|---|---|---|---|---|---|
| 2017 | 495 | – | 171 | 6.509 | 330,1 M€ | 47 | 30 |
| 2018 | 460 | – | 184 | 11.115 | 262,3 M€ | 60 | 33 |
| 2019 | 545 | 61 | 194 | 7.825 | 289,8 M€ | 67 | 37 |
| 2020 | 461 | 94 | 161 | 6.301 | 243,4 M€ | 75 | 23 |
| 2021 | 533 | 64 | 187 | 6.470 | 299,6 M€ | 103 | 29 |
| 2022 | 511 | 84 | 198 | 6.939 | 382,2 M€ | 107 | 22 |
| 2023 | 519 | 102 | 203 | 6.809 | 271,6 M€ | 114 | 30 |
| 2024 | 501 | 119 | 224 | 7.738 | 303,2 M€ | 138 | 28 |

(Nº e importe de ACO son los agregados del cuerpo del informe; por entidad solo se conocen
los de la muestra.)

## Código INE

`mapear_ine(nombre, provincia, tipo, claves)` reproduce la lógica de `municipio_claves` de
`warehouse/build.py`, pero sin abrir el warehouse. Las claves se construyen así
(`municipio_claves()`):

- se toman los nombres INE bilingües (`Alacant/Alicante`), el DIR3 (`Ayuntamiento de X`) de
  `ingest.hacienda_eell.entidades_cv()` y el `nombreppal` del inventario CONPREL
  (`data/raw/hacienda_eell/*_cv/tb_inventario.parquet`);
- se normalizan con `clave_nombre`: sin tildes, en mayúsculas, con el artículo pospuesto
  delante ("Vila Joiosa, la" o "Vilavella (la)" → "LA VILA JOIOSA") y con variante sin
  artículo;
- se cruza siempre dentro de la provincia, y las claves ambiguas se descartan.

La Sindicatura usa topónimos en valenciano también para municipios cuyo nombre oficial solo
está en castellano (Aiora/Ayora, Xest/Cheste, Sogorb/Segorbe, Oriola/Orihuela...). Para esos
casos hay una tabla revisada a mano, `ALIAS_INE`, con 112 entradas.

**Tasa de cruce de ayuntamientos: 4.027 de 4.029 filas (99,95 %).** En 2019-2024 cruzan el
100 %, y en 2023 y 2024 salen las 542 entidades municipales, rindan o no. Las dos filas sin
código son "Vilanova de la Reina" (Castelló, ejercicios 2017 y 2018 del informe 2017-2018),
un nombre que no corresponde a ningún municipio: probablemente es una errata del informe.
Las mancomunidades, diputaciones, entidades locales menores y áreas metropolitanas se
conservan sin `codigo_ine`.

## Base legal

- **Art. 218 del TRLRHL** (RDLeg 2/2004): el órgano interventor eleva al Pleno el informe
  anual de las resoluciones contrarias a sus reparos y de las anomalías en ingresos. El
  apartado 3 obliga a remitir anualmente al Tribunal de Cuentas (y, por extensión, al OCEX)
  las resoluciones y acuerdos contrarios a reparos y las anomalías de ingresos.
- **RD 424/2017**, régimen jurídico del control interno en las entidades del sector público
  local (RCIL). Los artículos relevantes son estos:
  - art. 12: reparos con efectos suspensivos;
  - art. 15: discrepancias y resolución contraria a reparos;
  - art. 28: omisión de la función interventora, que impide reconocer la obligación hasta
    que se convalide;
  - art. 37: informe resumen anual a la IGAE;
  - art. 39: régimen simplificado.
- **Instrucción de la Sindicatura** sobre la remisión de la información de control interno:
  https://www.sindicom.gva.es/instruccio-que-regula-la-remissio-dinformacio-relativa-a-lexercici-del-control-intern-de-les-entitats-locals
- Ley 6/1985 de Sindicatura de Comptes.

## Limitaciones

- **Por entidad solo hay indicadores Sí/No.** El número y el importe de ACO, OFP y AI por
  entidad solo se publican para la muestra (10 a 15 entidades al año). El resto de cifras son
  agregados por tipo y tramo de población.
- Los datos son autodeclarados por la Intervención de cada entidad en la Plataforma. Una
  entidad que no reporta un reparo no aparece, y la Sindicatura no audita la exhaustividad
  salvo en la muestra.
- **La cobertura de "no rinde" es incompleta.** Para 2017-2018 no hay lista de entidades que
  no rindieron. Para 2019-2022, el Annex II del informe 2023 refleja la situación a 31/10/2024,
  así que las entidades que rindieron tarde (después de la fecha de corte del informe de su
  ejercicio) no figuran ni en el Annex I ni en el Annex II. Por eso en 2019-2022 la suma
  rinden + no rinden queda por debajo del censo de unas 615-620 entidades. En 2023 y 2024 la
  suma coincide con el censo (621 y 620).
- **Hay incoherencias en la fuente.** Lludient figura en el Annex I de 2020 y como `NR` 2020
  en el Annex II de 2023; se mantiene la fila del Annex I. Una fila del Annex I de 2022 tiene
  como denominación "Entitat local menor" (errata del informe). La fila Total del Annex I de
  2021 da 443 entidades en plazo en lugar de 450.
- Los nombres de mancomunidades cambian entre años (castellano/valenciano, abreviaturas como
  "SBS L'Énova..."), así que no hay un identificador estable de entidad no municipal. Para
  series de mancomunidades haría falta una tabla de equivalencias o el DIR3/INVENS.
- `fecha_registro` se guarda tal cual. Los formatos varían (`29-abr-20`, `29-abr.-22`,
  `15/04/2025`), y en una fila de 2024 aparece una fecha serial de Excel (`45772,4250`).
- La licencia de reutilización no es explícita: es un documento público de un órgano
  estatutario y hay que citar la fuente.

## Indicadores propuestos

1. **Ayuntamiento con acuerdos contrarios a reparos (ACO) en el ejercicio N.** Es binario y
   sirve como serie 2017-2024. La persistencia es un dato relevante: 91 municipios
   comunicaron ACO en los seis ejercicios de 2019 a 2024.
2. **Omisión de fiscalización previa (OFP) en el ejercicio N.** Es la señal más grave,
   porque el gasto se compromete sin control previo (art. 28 RCIL). Conviene cruzarla con
   contratos menores de PLACSP: OFP más concentración de menores en un mismo proveedor, o
   más fraccionamiento.
3. **Opacidad: no rinde información de control interno** (`rinde = False`), con el número
   de ejercicios no rendidos en el quinquenio. Hay 7 municipios que no rindieron ninguno de
   los seis ejercicios 2019-2024 recogidos. También se puede usar la rendición fuera de plazo
   (`en_plazo = False`).
4. **Anomalías de ingresos (AI)**: prescripciones, falta de liquidación de tasas, etc.
5. **Intensidad, solo para la muestra**: ACO o OFP por cada 1.000 € de obligaciones
   reconocidas (con CONPREL) y peso de la contratación en los ACO. Sirve como etiqueta de
   verdad para validar los indicadores automáticos de contratación.
6. **Puntuación compuesta de control interno por municipio y año**: ACO + OFP + AI + no rinde
   + fuera de plazo. Se puede normalizar por tramo de población, porque la probabilidad de ACO
   crece mucho con el tamaño.
