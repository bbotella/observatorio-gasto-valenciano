# Transcripción manual (OCR) de PDF escaneados

Transcripciones hechas leyendo las imágenes de los PDF (sin tesseract) para rellenar huecos de otras fuentes. Salida en `data/semillas/ocr/*.jsonl`, con las mismas columnas que la tabla original más `fuente_ocr` (fichero y página del PDF, contando desde 1) y `confianza` (alta, media, baja). Algunas filas llevan `nota`. Solo partidos, grupos, coaliciones y entidades; de las listas de proveedores se han omitido los autónomos con nombre de persona.

Todas las cifras están en la moneda del informe: pesetas (`moneda` = ESP) hasta 1999, euros desde 2003. Los campos `*_eur` de las filas en pesetas se calculan con 166,386 ptas/€ y se redondean a 2 decimales, como en `electoral_formaciones.jsonl`.

| Fichero | Filas | Contenido |
|---|---|---|
| `sind_electoral_formaciones_ocr.jsonl` | 16 | Formaciones de 1987 (6), 1991 (6) y 1995 (4) |
| `sind_electoral_formaciones_2003_complemento_ocr.jsonl` | 4 | Campos que faltan en las filas de 2003 (solo los que aparecen en el texto) |
| `sind_electoral_entidades_ocr.jsonl` | 67 | Créditos bancarios (13) y proveedores que no informaron a la Sindicatura (54), 1987-2003 |
| `sind_electoral_incidencias_ocr.jsonl` | 28 | Resumen en español de incidencias por formación (mismo esquema que `electoral_incidencias.jsonl`; son resúmenes, no transcripciones literales) |
| `partidos_cuentas_anuales_ocr.jsonl` | 25 | Compromís 2020, balance y cuenta de resultados |
| `fpp_dotaciones_grupos_locales_ocr.jsonl` | 41 | València 2012-2014 (40) y crédito de grupos de la Diputación de València 2019 (1) |

## 1. Sindicatura, contabilidades electorales de 1987, 1991 y 1995

Ficheros `filedesel87v.pdf` (78 págs.), `filedesel91v.pdf` (52) y `filedesel95v.pdf` (32). Páginas leídas (PDF):

- **1987**: 16-18 (resultados), 21 (cuadro 1, subvención máxima), 23-24 (acomptes), 33-34 (cuadros 2 y 3), 37-54, 58-60 y 63-73 (secciones por partido), 74-77 (resumen y declaración). El cuadro 1 y los cuadros 2 y 3 están impresos con matricial muy degradado; se leyeron a 250-400 ppp y se completaron por aritmética (ver abajo).
- **1991**: 10-16, 21-49 y 50-51. Texto mecanografiado, legible. Los cuadros 1 y 2 de desglose por partido no aparecen en el escaneo (el índice salta de 2.1 a 2.2); las cifras salen del texto de cada partido.
- **1995**: 4-32. Todos los cuadros (1 a 13) son legibles.

Mapeo de campos:

- `gastos_no_electorales`: gastos declarados como electorales que la Sindicatura no considera tales (art. 130 LOREG: bienes duraderos, publicidad de otras elecciones).
- `gastos_fuera_periodo`: gastos anteriores a la convocatoria o posteriores a la elección (1987: suma de los dos tramos del cuadro 2).
- `gastos_no_justificados`: suma de «no degudament justificades» y «sense justificar / manquen de justificació documental» (el esquema original solo tiene una columna; el desglose está en la `nota` y en las incidencias).
- `deudas_entidades_credito`: importe dispuesto o transferido a la campaña del crédito, no el límite concedido.
- `importe_subvencionable` = mínimo entre la subvención máxima y los gastos regulares justificados (art. 127.1 LOREG), con `importe_subvencionable_calculado` = true, igual que 1999.
- `subvencion_pendiente` = subvención máxima menos anticipo. Es negativa cuando hay que devolver (CDS 1991, PDP 1987).
- `pct_votos`: 1991 y 1995 son los porcentajes impresos (sobre votos válidos incluidos los blancos). Los de 1987 los calculé sobre el total de la lista de resultados (1.986.283), porque el informe no da porcentajes.
- `proveedores_umbral` / `proveedores_no_informan`: empresas que facturaron más de 1 M de ptas (1991 y 1995) y las que no comunicaron la facturación (art. 133.4). En 1987 el informe no trae este apartado.

### Comprobaciones de totales

| Control | 1987 | 1991 | 1995 |
|---|---|---|---|
| Escaños suman 89 | sí | sí | sí |
| Votos de las formaciones frente al total impreso | 1.873.329 de las cinco con derecho + PDP, coincide con la lista | coincide con 2.008.109 incluidos 20.606 en blanco y las menores | coincide con 2.367.600 |
| Subvención por escaños y por votos frente al total del cuadro | 89.000.000 y 93.666.450: coincide | 111.339.000 y 120.637.682: coincide | 134.831.529 y 170.968.508: coincide |
| Subvención máxima total | 182.666.450: coincide | 231.976.682: coincide | 305.800.037: coincide |
| Anticipos frente al total | 53.600.520: coincide | 68.554.716: coincide | 80.858.580: coincide |
| Gastos declarados frente al total | 247.350.660: coincide | sin total impreso | 306.169.526: coincide |
| Gastos regulares justificados frente al total | 236.904.883 (suma); el cuadro 2 muestra `…36.904.68?` ilegible en las últimas cifras | sin total impreso | 303.999.333: coincide |
| Gastos declarados = regulares + no electorales + fuera de periodo + no justificados (cada formación) | cierra en todas salvo PSOE (90 ptas, ver abajo) | cierra en las seis | cierra en las cuatro |

### Dudas de lectura

- **1987, cuadros 2 y 3 (matricial degradado)**. Las columnas «fuera de periodo», «no electorales» y «no degudament justificades» no se leen con claridad en el cuadro. Los valores definitivos salen del texto de cada partido y de la identidad contable. Con ello se corrigieron tres lecturas del cuadro: IU-UPV no degudament justificades = 888.468 (el cuadro parecía 886.466; la suma de columnas del cuadro daba 2.002 ptas de menos que su total 5.703.515, y el texto de la página 66 da 888.468); PSOE no electorales 942.890 (leído 941.890); regulares de CDS 35.276.819 (leído `35.276.813` por la grafía; la declaración final da 35.276.819).
- **1987, PSOE**: el texto da fuera de periodo 173.156 (5.896 + 167.170), pero declarados − regulares − no electorales − no degudament justificats da 173.066. Diferencia de 90 ptas en la fuente; fila con confianza `media`. El cuadro da 5.855 + `187.1x0` (ilegible).
- **1987, IU-UPV**: `gastos_no_justificados` = 888.468 + 1.088.000 (publicidad en TVE sin documento).
- **1987, UV**: deuda 10.000.000 es el préstamo; se ingresaron 9.900.000.
- **Cuadro 1 de 1987**: los importes se verificaron con 1.000.000 × escaños y 50 × votos; todos cuadran.
- **1991**: la fila de CDS tiene `subvencion_pendiente` = −3.206.757 (importe a tornar del cuadro 1.6.3).
- **1991 PP**: el crédito del Banco Español de Crédito tiene límite 300 M a nivel nacional; se recoge lo transferido a Corts (38.263.654).
- **1995 PSOE**: 14 empresas por encima de 1 M, 1 sin informar (Correos y Telégrafos). **1995 EUPV**: la deuda se toma neta de lo usado en municipales.

## 2. Sindicatura, elecciones de 2003

`156811735415681173520217860.pdf` (22 págs.). **Los cuadros 1 a 12 no están en el PDF**: no hay imágenes embebidas (`pdfimages` no lista ninguna) y el texto trae el marcador `+++ quadre N, pàg. X +++` en su lugar. No se puede transcribir votos, escaños, subvención máxima ni los cuadros de desglose. Solo existe texto narrativo, del que se sacaron (fichero `…_2003_complemento_ocr.jsonl`, págs. 12-20 del PDF):

- anticipo de la subvención: PP 352.879, PSOE 250.973, EUPV 40.542 (BNV no cobró);
- gastos declarados: PP 993.597, PSOE 659.973, EUPV 203.171, BNV 72.637;
- no electorales (PP 4.959) y no justificados (EUPV 5.791);
- créditos (PP 619.620 transferidos, PSOE 401.253, EUPV 250.000);
- empresas que no informaron: PP 8 de 12, EUPV 2 de 2, BNV 1 de 2.

Comprobación: EUPV 197.380 + 5.791 = 203.171 declarados (cuadra); PSOE 659.973 declarados = regulares. PP: 993.597 − 988.639 = 4.958, el texto dice 4.959 (se mantiene el texto). Los votos y la subvención máxima de 2003 siguen sin fuente en el repositorio.

## 3. Compromís, cuentas anuales de 2020

`data/raw/partidos/compromis/balanc-2020-c.pdf` y `cta-resultats-2020-c.pdf`, pág. 1 de cada uno. Conceptos tomados de las filas de 2019 y 2021 (`partida`, entidad `Coalició Compromís`, columna «consolidado»).

Comprobaciones aritméticas, todas exactas al céntimo: activo no corriente 243.726,57 + corriente 793.336,19 = 1.037.062,76; patrimonio neto 923.478,54 + pasivo no corriente 590,96 + pasivo corriente 112.993,26 = 1.037.062,76; excedentes anteriores 871.726,92 − 599.669,55 = 272.057,37 y + resultado 651.421,17 = 923.478,54; ingresos públicos 1.781.701,61 + 15.058,92 = 1.796.760,53; privados 250.914,42 + 866.471,90 + 19.396,73 + 25.161,36 = 1.161.944,41; total ingresos 2.958.704,94; gastos 1.473.857,55 + 803.868,42 + 9.632,56 = 2.287.358,53; resultado ordinario 671.346,41 y, tras excepcionales (+391,67), electoral (−51,53) y financieros (−20.265,38), 651.421,17. Coincide con el balance.

Dudas: `servicios_exteriores` se toma de la línea 4.a) (803.008,62), que es la etiqueta literal; si las filas de otros años usan la línea 4 completa (803.868,42) habrá una diferencia de 859,80 de tributos. Se añaden `deuda_entidades_credito` (y cp y lp) a 0, porque el balance muestra «-» en esas partidas, y `gastos_electorales` 51,53, igual que en 2019.

## 4. Ayuntamiento de València, dotaciones a grupos 2012-2014

`Informe_I.G._Grupos_Politicos_2012.pdf` (3 págs.), `Informe_Intervencio_municipal_2013.pdf` (4) e `Informe_Intervencio_municipal_2014.pdf` (6; la pág. 6 está en blanco). Concepto `asignado` y `justificado` por grupo; en 2013 y 2014 se añaden `tesoreria_inicial` y `tesoreria_final` (conceptos nuevos que el esquema original no tenía).

Totales: asignado 208.932,00 (2012, coincide con el total del informe) y 167.145,60 (2013 y 2014, coincide con el crédito presupuestario); justificado 194.555,44, 149.936,91 y 140.018,62 (los informes no dan total).

Notas:
- Compromís 2012 justificó 2.623,77 € más que su asignación (el informe lo dice; reproduce la diferencia 25.435,77 − 22.812,00).
- Tesorería de Compromís: 31/12/2013 = 11.786,74 (informe de 2013) frente a 1/1/2014 = 11.586,74 (informe de 2014). Diferencia de 200,00 € en la fuente.
- El CIF del PP se imprime como `V4687273` (falta un dígito frente a `V46872743` de otros años); se deja `nif` vacío para el PP.
- `criterio_fijo` y `criterio_variable` solo en `asignado`: 2012 variable 467 (rebajado de 600; fijo no indicado); 2013 y 2014 fijo 4.000 anual y 382 por concejal y mes. Los informes de 2014 solo recuerdan los acuerdos de 2013, por lo que se aplica el mismo criterio.

### Diputación de València 2019

`presupuesto_gastos_2019.pdf`, pág. 2: órgano 001 Presidència, subprograma 912.01, aplicación 482.00, 129.716,96 €. Es el crédito de funcionamiento de los grupos políticos, comparable con `credito_inicial_48200` de 2020-2025 (211.375 y 206.217,53). La URL de la fila es la del enlace «PPOST-DESPESES» de la página de transparencia de 2019, no verificada.

## No hecho

- **Corrección de erratas de 2015 de la Sindicatura** (`fileValencicorrecciderrades.pdf`, 48 págs.): es un anexo del Compte General de Les Corts sin relación con la financiación de partidos. No se transcribió.
- Faltan los cuadros de 2003, que no están en el PDF (ver arriba).
- No se transcribieron los cuadros por naturaleza del gasto (cuadro 3 de 1987, cuadro 8 de 1995) ni los ingresos por partidas.
