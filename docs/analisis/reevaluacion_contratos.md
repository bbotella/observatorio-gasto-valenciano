# Reevaluación de los indicadores de contratos tras la depuración

- **Código:** `analysis/reevaluacion_contratos.py`. Se ejecuta con `uv run python -m analysis.reevaluacion_contratos` (`--revisar` imprime la ficha de cada caso).
- **Salida:** `data/raw/revisiones/reevaluacion_contratos.csv` (fuera de git): los 564 casos revisados con su estrato, peso, clase, subcausa y nota.
- **Indicadores:** los 21 de `alertas_contratos` y la tabla `fraccionamiento_vinculadas`.
- **Fecha:** 11-12-2026, sobre el almacén reconstruido tras integrar las revisiones (`docs/analisis/revision_*.md`, secciones «Integración»).

## Resumen

Precisión = proporción ponderada de **señal plausible** en la muestra, con el criterio de la revisión original de cada indicador. Entre paréntesis, IC 95 % de Wilson sobre el n efectivo de Kish.

| Indicador | Alertas | Muestra (n ef.) | Antes | **Después** | Legítimo | Artefacto | Indet. | Peso actual → propuesto |
|---|---:|---:|---|---|---:|---:|---:|---|
| `oferta_unica` | 18.533 | 30 (24) | 80 % (64–90) | **100 %** (86–100) | 0 % | 0 % | 0 % | 1,0 → **1,0** |
| `oferta_unica_sda` | 2.319 | 20 (8) | 5 de 5 | **99 %** (66–100) | 0 % | 0 % | 1 % | 0,5 → **0,5** |
| `negociado_sin_publicidad` | 2.640 | 30 (23) | 6 % (2–19) | **23 %** (10–43) | 52 % | 11 % | 15 % | 0,7 → **0,25** |
| `emergencia` | 1.353 | 30 (22) | 20 % (10–36) | **34 %** (18–55) | 52 % | 5 % | 9 % | 0,5 → **0,2** |
| `emergencia_impropia` | 248 | 20 (13) | 6 de 7 | **63 %** (37–83) | 37 % | 0 % | 0 % | 1,0 → **0,4** |
| `emergencia_dana_tardia` | 112 | 20 (16) | 1 de 1 | **58 %** (35–78) | 13 % | 27 % | 1 % | 0,8 → **0,35** |
| `plazo_corto` | 2.557 | 30 (23) | 47 % (32–63)¹ | **69 %** (49–84) | 25 % | 6 % | 0 % | 0,8 → **0,8** |
| `plazo_corto_un_dia` | 1.155 | 20 (11) | —¹ | **72 %** (43–90) | 28 % | 0 % | 0 % | 0,4 → **0,5** |
| `menor_cerca_umbral` | 21.429 | 30 (23) | 65 % (48–79) | **46 %** (27–65) | 54 % | 0 % | 0 % | 0,3 → **0,55** |
| `menor_supera_umbral` | 505 | 30 (22) | 36 % (22–53) | **71 %** (50–86) | 8 % | 11 % | 10 % | 0,6 → **0,65** |
| `menor_igual_umbral` | 287 | 20 (14) | 5 de 5² | **100 %**² (78–100) | 0 % | 0 % | 0 % | 0,1 → **0,05** |
| `fraccionamiento` | 59.760 | 30 (22) | 32 % (19–48) | **67 %** (46–83) | 29 % | 0 % | 4 % | 0,5 → **0,6** |
| `fraccionamiento_concentrado` | 16.716 | 30 (23) | previsto 55 % | **55 %** (35–73) | 39 % | 0 % | 6 % | 0,5 → **0** |
| `fraccionamiento_vinculadas` | 727 filas | 30 (22) | 40 % (25–57) | **58 %** (38–76) | 36 % | 0 % | 6 % | — → **0,55** |
| `modificacion_excesiva` | 111 | 30 (27) | 6 % (2–18) | **22 %** (10–40) | 27 % | 35 % | 16 % | 0,8 → **0,2** |
| `prorroga_excesiva` | 5 | 5 (censo) | — | **2 de 5** | 1 | 1 | 1 | 0,4 → **0,4** |
| `empresa_reciente` | 3.855 | 30 (22) | 13 % (6–28) | **14 %** (5–34) | 86 % | 0 % | 0 % | 0,3 → **0** |
| `empresa_reciente_sin_concurrencia` | 905 | 20 (11) | — | **100 %**³ (75–100) | 0 % | 0 % | 0 % | 0,5 → **1,0** (0,6³) |
| `oferta_sin_baja` | 2.308 | 30 (23) | 5 % (2–18) | **5 %** (1–21) | 19 % | 2 % | 74 % | 0,2 → **0** |
| `oferta_sin_baja_ofertas_encima` | 29 | 29 (censo) | — | **69 %** (51–83) | 17 % | 14 % | 0 % | 0,6 → **0,7** |
| `oferta_sin_baja_unica_admitida` | 58 | 20 (17) | 2 de 2 | **72 %** (48–87) | 28 % | 0 % | 0 % | 0,6 → **0,7** |
| `adjudicacion_sobre_presupuesto` | 58 | 30 (28) | 2,8 % (0,8–9,1) | **31 %** (17–49) | 37 % | 14 % | 18 % | 0,8 → **0,3** |

¹ La revisión de `plazo_corto` medía junto el día de falta: 47 % de señal, de la que el 26 % faltaba por más de un día y el 21 % por uno solo. Hoy son dos indicadores disjuntos.
² «Señal mínima» con el criterio original: un importe igual al umbral incumple el art. 118 por 0 €. Por eso su peso propuesto es casi nulo pese a la precisión.
³ Circular: el subindicador se definió con el criterio de señal de la revisión (sin concurrencia y 15.000 € o más), así que la muestra solo puede confirmarlo. La fórmula da 1,0; se recomienda 0,6 (ver «Pesos»).

**Lectura rápida.**
- **La depuración funcionó** en los indicadores que tenían ruido identificable: oferta única (80 → 100 %), fraccionamiento (32 → 67 %), supera el umbral (36 → 71 %), plazo corto (47 → 69 %), sobre presupuesto (3 → 31 %), modificación excesiva (6 → 22 %), negociado (6 → 23 %), vinculadas (40 → 58 %). En todos, la precisión medida cae dentro o cerca de la prevista por la revisión.
- **No mejoraron** `empresa_reciente` (14 %) ni `oferta_sin_baja` (5 %), como estaba previsto: sus reglas quitaban artefactos, pero lo que queda es sobre todo sin materialidad o sin datos de ofertas (74 % indeterminado). Su papel lo cumplen hoy los subindicadores.
- **`menor_cerca_umbral` baja a 46 %** (65 % antes; los intervalos se solapan). La mitad de la muestra son menores aislados: un importe a 1 € del umbral es legal. La regla C4 (exigir compañía) no se aplicó.
- **Subindicadores de emergencia por debajo de lo esperado:** `emergencia_impropia` 63 % y `emergencia_dana_tardia` 58 %. La impropia marca emergencias reales (COVID, averías de agua, DANA) que mencionan «continuidad» o «servicio esencial»; la DANA tardía marca contratos ajenos a la DANA por estar en un municipio afectado. Con tres reglas, la DANA tardía pasaría al 100 % en la muestra.
- **`fraccionamiento_concentrado` no es más preciso que el resto del fraccionamiento** (55 % frente a 67 %; 51 % frente a 53 % ponderando la gravedad): en esta muestra, la regla F7 no separa mejor las señales fuertes. Se propone no sumarle peso.

## Método

**Muestra.** Para cada indicador, alertas actuales de `alertas_contratos` (una por contrato) o filas de `fraccionamiento_vinculadas` (una por fuente y contrato; 724 de 727 filas, porque hay contratos repetidos):
- las **5 de mayor importe** con certeza (peso 1);
- el resto, proporcional a los estratos **ámbito** (local, autonómica, estatal en la CV) × **importe** (sobre o bajo la mediana del indicador) × **periodo** (antes o después del 1-7-2023), con al menos un caso por estrato;
- **30 casos** en los indicadores principales y **20** en los subindicadores (subconjuntos de otro indicador o variantes de menor gravedad); `oferta_sin_baja_ofertas_encima` (29) y `prorroga_excesiva` (5) se revisan enteros;
- semilla `20261212` + nº de indicador (`numpy.random.default_rng`). Cada caso pesa el tamaño de su estrato entre los casos muestreados en él.

En total, **564 casos** (547 contratos distintos).

**Rasgos.** El módulo reutiliza las funciones de las revisiones originales para que el criterio sea el mismo:
- todas las versiones de la entrada PLACSP (`revision_ejecucion.cargar_entradas`) y los rasgos de procedimiento (`revision_procedimientos.rasgos`: ofertas por resultado, motivo, sistema, CPV, marcas de DANA, COVID, exclusividad, prórroga…);
- en los menores, la ventana de 12 meses del indicador (`revision_menores.ventanas`), los menores «hermanos» del órgano (mismo adjudicatario u objeto parecido en ±12 meses) y la lista de esos contratos;
- en las vinculadas, los menores del grupo de empresas y los cargos de control compartidos (sin nombres);
- en `plazo_corto`, todas las fechas de anuncio de licitación y de fin de ofertas de cada versión, y los festivos dentro del plazo;
- en modificaciones y prórrogas, los registros de `modificaciones` (importe, final, duración, nota, marca de prórroga);
- en empresas, el cruce con el BORME y la numeración del NIF (`revision_ejecucion.ContextoEmpresas`);
- en `oferta_sin_baja`, ofertas mínima y máxima sobre el presupuesto y el motivo; en `adjudicacion_sobre_presupuesto`, la causa sugerida de su revisión.

**Clasificación.** Cada caso se revisó a mano con esos rasgos y la entrada completa; la clase, la subcausa y la nota están en `REVISION`. Clases: `señal_plausible`, `legitimo_explicable`, `artefacto_datos` e `indeterminado`, con las mismas definiciones de cada revisión original. Dos criterios nuevos, aplicados por igual en todos los indicadores de procedimiento y plazos:
- **`importe_de_menor`**: un negociado sin publicidad o un plazo corto en un contrato que, por importe, podía adjudicarse directamente como menor es legítimo: el procedimiento usado da más concurrencia que la exigible. Afecta a 4 casos de negociado, 1 de plazo corto y 3 de plazo corto de un día (sensibilidad: si contaran como señal, negociado subiría al 41 %, plazo corto al 71 % y plazo corto de un día al 95 %).
- **`sector_especial_art318`**: Aena, Correos y las autoridades portuarias contratan con instrucciones propias por debajo de los umbrales armonizados (la revisión de plazos ya lo hizo con Correos).

**Precisión.** Proporción ponderada de señal sobre todos los casos (los indeterminados cuentan como no señal); IC de Wilson sobre el n efectivo de Kish. La comparación con «antes» usa la cifra de la revisión original (ver `PRECISION_ANTES`): para los subindicadores nuevos solo existe, a veces, la proporción de su patrón en la muestra original.

## Falsos positivos residuales por indicador

### Procedimientos

- **`oferta_unica` (100 %).** Los 30 casos son licitaciones con una sola oferta en todas las versiones y en el motivo. Hay dos errores de importe que no afectan a la alerta (un presupuesto de 210 € para un contrato de 38.998 € en Dolores; una oferta en céntimos en Burjassot).
- **`oferta_unica_sda` (99 %).** Todas son contratos específicos de un SDA; uno es la renovación de licencias de SAS (solo el fabricante puede ofertar) y otro el mantenimiento del sistema Pyxis del Hospital Marina Baixa (indeterminado: probablemente el fabricante).
- **`negociado_sin_publicidad` (23 %; 34 % con las reglas propuestas).** Lo legítimo que queda:
  - **importe de menor** (19 % ponderado): negociados de 2.000–15.000 €;
  - **patrimoniales** (14 %): compra de una parcela en Llaurí, enajenación de un solar en Benijófar (dos veces);
  - **exclusividad técnica** no reconocida por NSP4 (12 %): extensión del ATP de FGV, equipamiento complementario de la resonancia de 7T de la UV, mantenimiento de sistemas propios;
  - **prórrogas** publicadas como contrato (11 %, artefacto): «Prórroga del servicio de taxi», o «Resolución de prórroga» en el motivo (NSP8 solo mira el objeto y no excluye);
  - artísticos con CPV 92310 (NSP3 solo cubre 92311/92312/9236), patrocinios y una emergencia COVID con tramitación urgente (código 2).
  - Indeterminados: el Termalismo Valenciano (9,7 y 11,6 M€: solo los balnearios pueden prestarlo, pero el negociado no cita la causa), Aena y la APV con instrucciones propias, y un proyecto de València que puede venir de un concurso de proyectos.
- **`emergencia` (34 %).** La señal es sobre todo DANA tardía (15 %), emergencia impropia (9 %) y sin causa (9 %). Lo legítimo:
  - **DANA de órganos estatales** sin municipio ni la palabra DANA (Carreteras del Estado, 14,6 M€ a los 41 días);
  - **COVID sin la palabra** en 2020-2021 (purificadores y mamparas en juzgados, habitación de presión negativa, Certificado Verde Digital);
  - averías y daños reales.
- **`emergencia_impropia` (63 %).** Las reversiones de Dénia, Manises y Torrevieja, las concesiones de transporte caducadas y los socorrismos de temporada son señal. El patrón marca también emergencias reales que dicen «servicio esencial» (impulsión de agua de Callosa d'En Sarrià), «la empresa que actualmente presta» (limpieza COVID de la UV) o «continuidad» de servicios municipales tras la DANA.
- **`emergencia_dana_tardia` (58 %; 100 % con las reglas).** Tres tipos de falso positivo:
  - la marca DANA viene **solo del municipio** y el contrato no tiene que ver: vinilar puertas en Llíria, equipos informáticos de Alzira por abierto simplificado, una mampara de un juzgado de paz (34 de 112 alertas no nombran la DANA en ningún sitio);
  - **otra DANA**: la «DANA Adam» de Pego cuenta días desde el 29-10-2024 (7 alertas);
  - **no es una emergencia**: reconstrucción del Raval de Algemesí por procedimiento abierto con 10 ofertas; depósito de la Vall d'Albaida con 12.

### Plazos

- **`plazo_corto` (69 %; 91 % con las reglas).** Falsos positivos:
  - **sectores especiales y art. 318** (12 %): Correos (obras en Baleares y Mallorca) y Aena;
  - **al alza** que `_excluido_lcsp(al_alza=False)` deja pasar por ser concesiones de servicios: quiosco-bar, caseta de fiestas, tienda en el campus (11 %);
  - **armonizado erróneo** (6 %): contratos de 116.894 y 197.160 € marcados como armonizados en PLACSP, con lo que se les exigen 25 días cuando el mínimo es 15 (869 licitaciones del almacén tienen la marca con un valor estimado bajo cualquier umbral armonizado);
  - **fin de ofertas cambiado** en versiones posteriores (zonas verdes de Alicante: el anuncio fijó el 17-11-2025, 32 días, y la última versión dice 1-11);
  - el presupuesto de 44,5 M€ de Les Coves de Vinromà, ya conocido.
- **`plazo_corto_un_dia` (72 %).** Además de Aena, tres contratos de 688–11.650 € que podían ser menores. Dos de las 15 señales dependen de contar como festivos el 19-3-2026 y el 24-6-2024 (calendario pendiente de contrastar).

### Contratos menores

- **`menor_cerca_umbral` (46 %).** Lo legítimo son menores **aislados** (54 %): ningún otro menor del órgano al mismo adjudicatario u objeto parecido suma el umbral. La similitud léxica da algún falso «acompañado» (el procurador del aeropuerto de Alicante «se parece» a unas mejoras de montacargas por el nombre del aeropuerto).
- **`menor_supera_umbral` (71 %).**
  - **magnitud relativa al presupuesto** (4 casos, con certeza): adjudicados de 10 o 100 veces el presupuesto (Forcall, Guardamar, Chilches, Sant Vicent) que S2 no ve porque solo mira 10 veces el umbral;
  - prórrogas y dos contratos en una entrada publicados como menor;
  - **ofertas sumadas como adjudicación** en el CP de Villena (error de datos nuevo, ver abajo);
  - agentes de ciencia que `RE_AGENTE_CIENCIA` no reconoce (ISABIAL, Consorcio Espacial Valenciano) y la DA 54.ª de 2018.
- **`menor_igual_umbral` (100 % de señal mínima).** Sin artefactos. Muchos tienen presupuesto e importe de 15.000 € redondos («materiales de construcción», «pinturas y barnices»): parecen bolsas de gasto con tope, no adjudicaciones exactas.
- **`fraccionamiento` (67 %).** El 38 % ponderado son **recurrentes del mismo tipo** (señal débil: centenares de compras de material informático o de laboratorio de la UJI, ferretería, impresión). Las señales fuertes (mismo proyecto, serie al umbral, compra recurrente sobre 50.000 €) suman el 29 %. Lo legítimo:
  - **viajes** (billetes y hoteles de la UJI y de Alicante): 1.337 alertas tienen ese objeto;
  - **ediciones anuales** de un mismo evento que caen en la misma ventana de 12 meses (Promercat 2025 y 2026, barrido de fiestas 2022 y 2023, luces de Navidad);
  - objetos distintos.
- **`fraccionamiento_concentrado` (55 %).** Mismos tipos. F7 conserva las ediciones anuales de objeto idéntico (su condición c: objetos parecidos que suman el umbral en 12 meses, como las luces de Navidad de 2024 y 2025 a 365 días) y objetos distintos de importe alto.
- **`fraccionamiento_vinculadas` (58 %).** Lo legítimo es, como en la revisión, publicidad en cabeceras distintas de un grupo (Prensa Ibérica, Mediterráneo, Prime TV: 25 %) y objetos distintos. Queda un duplicado PLACSP-REGCON que V1 no reconoce porque exige la misma fecha (la misma obra de Alcoy con fecha 17-9 en REGCON y 14-10-2021 en PLACSP).

### Ejecución

- **`modificacion_excesiva` (22 %).** Sigue dominada por problemas de registro (35 % artefacto):
  - **registros incoherentes** (18 %): el «importe de la modificación» es el nuevo total del proyecto (Juez Borrull, albergue de Torrevieja, Colegio Mayor Luis Vives), reducciones anotadas como aumentos (importe final menor que la modificación) o finales absurdos (8,3 M€ con final de 1 € en Albatera);
  - **50 % exacto** (10 %): 436.363,64 sobre 872.727,27 € da 50,0000006 %;
  - **prórrogas sin nota** (16 %, legítimo): seguros que duplican cada lote al renovar, registros que añaden 12 meses o la mitad del importe anual.
- **`prorroga_excesiva` (2 de 5).** Una suma las prórrogas de dos lotes (Borriana: 48 meses reales, 72 calculados) y otra es la dirección de obra de un pabellón (art. 29.7: va ligada a la obra).
- **`empresa_reciente` (14 %).** El 85 % son contratos sin materialidad (< 15.000 € en el primer año). Las señales son exactamente las de `empresa_reciente_sin_concurrencia`.
- **`empresa_reciente_sin_concurrencia` (100 %, circular).** Tres casos son menores con 2–4 ofertas: hubo cierta concurrencia aunque la regla E5 solo la reconozca en abiertos y restringidos.
- **`oferta_sin_baja` (5 %).** El 74 % no tiene ofertas registradas (O6, que hoy solo es matiz). Lo demás son presupuestos máximos o **ofertas en otras unidades** (porcentajes o céntimos: 450 alertas tienen una oferta máxima de más de 3 veces o menos del 1 % del presupuesto).
- **`oferta_sin_baja_ofertas_encima` (69 %).** Artefactos: ofertas de 9,75–100 veces el presupuesto (no son importes) y una prórroga. Legítimas: **5 emergencias** (Ibi, Calp, ordenadores de la DANA), en las que el presupuesto se fija con la oferta elegida entre las pedidas.
- **`oferta_sin_baja_unica_admitida` (72 %).** Los 5 legítimos son suministros por **precios unitarios** (combustible, consumibles, vestuario, licencias de tracto sucesivo): el importe es el máximo de consumo.
- **`adjudicacion_sobre_presupuesto` (31 %; 51 % con las reglas).** Quedan **contratos basados en acuerdos marco o SDA** (6 de 30; R1–R7 no excluyen `sistema_contratacion_code` 3 y 4), prórrogas publicadas como licitación, cánones de bares y restauración, suministros por consumo y presupuestos anuales con duración plurianual (Utiel: 1,997 veces con 24 meses).

## Reglas adicionales propuestas (no aplicadas)

Alertas actuales que quitaría cada regla y casos de la muestra que quitaría. **Ninguna quita una señal de la muestra.**

| Regla | Indicador | Qué hace | Alertas que quita | Muestra: quita |
|---|---|---|---:|---|
| NSP9 importe de menor | `negociado_sin_publicidad` | Importe < 40.000 € en obras o < 15.000 € en el resto | 804 de 2.640 | 5 legítimos, 1 artefacto |
| NSP10 artístico y emergencia | `negociado_sin_publicidad` | CPV 92310 o «servicios artísticos»; «emergencia» en el motivo con tramitación ≠ 3 | 116 | 2 legítimos |
| NSP8b prórroga | `negociado_sin_publicidad` | «Prórroga» en el objeto **o el motivo** (hoy solo matiz del objeto) | 146 | 2 artefactos |
| EM5 DANA estatal | `emergencia` | Órgano estatal, objeto de daños o reconstrucción, ≤ 180 días tras el 29-10-2024 | 20 de 1.353 | 3 legítimos |
| EM6 DANA solo por municipio | `emergencia_dana_tardia` | Ni objeto, ni motivo, ni REGCON nombran la DANA | 34 de 112 | 5 artefactos, 1 indet. |
| EM7 otra DANA | `emergencia_dana_tardia` | «DANA Adam» u otra DANA posterior en el texto | 7 | 2 legítimos |
| EM4 con competencia | `emergencia_dana_tardia` | Abierto o restringido con ≥ 3 ofertas (hoy matiz) | 1 | 1 artefacto |
| P7 armonizado bajo umbral | `plazo_corto` | Marca armonizada con valor estimado < 139.000 € (< 5,35 M€ en obras): mínimo no armonizado | 54 de 2.557 | 1 artefacto |
| P8 fin de ofertas original | `plazo_corto` + `_un_dia` | Una versión anterior fijó un fin de ofertas posterior con el que se cumple | 20 de 3.712 | 1 artefacto (Alicante) |
| P9 importe de menor | `plazo_corto` (y `_un_dia`) | Valor estimado bajo el umbral del contrato menor | 493 de 2.557 | 5 legítimos |
| P10 Correos, Aena, puertos | `plazo_corto` | Esos órganos con valor estimado < 431.000 € (sectores especiales) | 211 | 4 legítimos |
| S8 magnitud sobre presupuesto | `menor_supera_umbral` | Adjudicado ≈ 10 o 100 veces el presupuesto | 15 de 505 | 4 artefactos |
| S9 varios resultados | `menor_supera_umbral` | Varios resultados y adjudicado > 1,5 × presupuesto | 2 | 1 artefacto |
| S10 prórroga | `menor_supera_umbral` | «Prórroga» en el objeto | 3 | 1 artefacto |
| F8 viajes | `fraccionamiento` | Billetes, alojamientos, desplazamientos | 1.337 de 59.760 | 1 legítimo |
| V1b duplicado sin fecha | `fraccionamiento_vinculadas` | Gemela de PLACSP del mismo grupo, tipo e importe a ±60 días | 6 de 239 de REGCON | 1 artefacto |
| M6 redondeo | `modificacion_excesiva` | Exigir más del 50,01 % | 5 de 111 | 2 artefactos |
| M7 final incoherente | `modificacion_excesiva` | Algún registro con importe final menor que la modificación | 4 | 2 artefactos |
| O8 precios unitarios | `oferta_sin_baja_unica_admitida` | O5 también en el subindicador | 8 de 58 | 5 legítimos |
| O9 emergencia | `oferta_sin_baja_ofertas_encima` | Tramitación de emergencia | 5 de 29 | 5 legítimos |
| O10 otras unidades | `oferta_sin_baja` | Oferta máxima > 3 × o < 1 % del presupuesto | 450 de 2.308 | 3 artefactos, 2 legít., 3 indet. |
| R10 basado en AM o SDA | `adjudicacion_sobre_presupuesto` | `sistema_contratacion_code` 3 o 4 | 14 de 58 | 6 legítimos |
| R11 prórroga y canon | `adjudicacion_sobre_presupuesto` | «Prórroga», bar, cafetería o restauración en el objeto | 7 | 3 artefactos, 2 legít. |

Otras propuestas sin censo automático:
- **`emergencia_impropia`:** no marcar como impropia una emergencia cuyo texto dice COVID entre 2020 y 2022 o nombra una avería («rotura», «impulsión»), aunque diga «servicio esencial» o «actualmente presta».
- **`prorroga_excesiva`:** calcular las prórrogas por lote (`numero_contrato`) y tomar el máximo, no la suma; excluir los servicios ligados a una obra (CPV 71, dirección de obra: art. 29.7).
- **`modificacion_excesiva`:** tratar como prórroga el registro que añade duración y cuyo importe es la parte proporcional del adjudicado; reconstruir la cadena de importes también en los contratos de un solo lote (hoy solo en los de varios).
- **`empresa_reciente_sin_concurrencia`:** no contar como «sin concurrencia» el menor con 3 o más ofertas registradas.
- **`RE_AGENTE_CIENCIA`:** añadir ISABIAL y el Consorcio Espacial Valenciano.

**Precisión de la muestra si se aplicaran** (mismos pesos, quitando los casos afectados): `plazo_corto` 91 % (69–98), `emergencia_dana_tardia` 100 % (72–100), `adjudicacion_sobre_presupuesto` 51 % (30–72), `negociado_sin_publicidad` 34 % (16–58), `oferta_sin_baja_ofertas_encima` 83 %, `oferta_sin_baja_unica_admitida` 100 %, `modificacion_excesiva` 26 %. El resto apenas cambia.

## Errores de datos nuevos

1. **Ofertas registradas como resultados en los menores** (`warehouse/build.py`, corrección del error 4 de `revision_ejecucion.md`). Cuando un menor sin lotes trae varios resultados a empresas distintas, el almacén los suma. En el CP de Villena eran las tres ofertas pedidas (10.944–11.206 € cada una frente a un presupuesto de 12.397 €) y el importe pasa a 33.155 €. Hay 4 menores con varios resultados y un adjudicado de más de 1,5 veces el presupuesto; 2 están en `menor_supera_umbral`. Conviene no sumar en los menores cuando cada resultado está cerca del presupuesto.
2. **Fin de ofertas de la última versión.** `fecha_fin_ofertas` sale de la última versión, que a veces cambia la fecha del anuncio (zonas verdes de Alicante: 17-11 en el anuncio, 1-11 en las versiones posteriores). En 20 de las 3.712 alertas de plazo, el fin de ofertas de una versión anterior hace que el plazo cumpla.
3. **Marca de regulación armonizada.** 869 licitaciones tienen `sujeto_regulacion_armonizada = 'true'` con un valor estimado inferior a cualquier umbral armonizado de 2018–2026; el indicador de plazo les exige el mínimo armonizado.
4. **Modificaciones:** registros cuyo importe es el nuevo total (o reducciones con signo positivo): 23 registros de 22 contratos tienen un importe final menor que la modificación; y prórrogas sin nota que `es_prorroga` no reconoce.
5. **Prórrogas por lote sumadas** en `prorroga_excesiva` (1 de las 5 alertas).
6. **Marca DANA por municipio** en contratos sin relación y días de DANA contados desde el 29-10-2024 para otras DANA posteriores (34 y 7 de las 112 alertas de DANA tardía).
7. **Importes de oferta en otras unidades** (porcentajes, céntimos, precios unitarios): ofertas de 85,9 y 94,0 en la depuradora de Castelló (17,2 M€), de 87 veces el presupuesto en Les Arts, de 100 veces en Requena.
8. **Errores de magnitud entre presupuesto y adjudicación** en menores: 15 alertas de `menor_supera_umbral` con un adjudicado de 10 o 100 veces el presupuesto.

## Pesos propuestos

**Fórmula.** El peso de un indicador mide cuánto aumenta una alerta la probabilidad de que el contrato tenga una irregularidad. Se toma el log-odds de la precisión, escalado para que una precisión del 10 % valga 0, una del 50 % valga 0,5 y una del 90 % valga 1:

  peso = clip( (logit(p*) − logit(0,10)) / (logit(0,90) − logit(0,10)), 0, 1 ), redondeado a 0,05

donde:
- **p\*** es la precisión **ponderada por gravedad**, encogida hacia 0,5 con medio caso de cada clase (estimador de Jeffreys: p\* = (k + 0,5)/(n_ef + 1)). La gravedad recoge lo que la revisión original llamó señal débil o mínima: las recurrentes del mismo tipo (0,5), el día de falta (0,5), la oferta única en un SDA (0,5), el menor sobre el umbral a un proveedor exclusivo (0,5) y el importe igual al umbral (0,1);
- se suman **0,10** si el indicador coincide con las incidencias de su mismo tipo de la Sindicatura a nivel de contrato (p < 0,05 en `validacion_sindicatura.md`): menor cerca del umbral, fraccionamiento, emergencia, plazo corto, plazo corto de un día y oferta única. Las validaciones por ayuntamiento no se usan: no distinguen nada del tamaño;
- **subindicadores:** sus alertas suman los dos pesos. Al indicador padre se le da el peso de la precisión de sus alertas que **no** están en ningún subindicador, y al subindicador la diferencia hasta el peso de su propia precisión. Así, una emergencia impropia pesa en total lo que vale su precisión (0,2 + 0,4 = 0,6) y una emergencia ordinaria solo 0,2.

| Indicador | Precisión | Ponderada por gravedad | Resto del padre | Peso actual | **Propuesto** | Total de la alerta |
|---|---:|---:|---:|---:|---:|---:|
| `oferta_unica` | 100 % | 1,00 | | 1,0 | **1,0** | 1,0 |
| `oferta_unica_sda` | 99 % | 0,49 | | 0,5 | **0,5** | 0,5 |
| `negociado_sin_publicidad` | 23 % | 0,23 | | 0,7 | **0,25** | 0,25 |
| `emergencia` | 34 % | 0,34 | 0,13 | 0,5 | **0,2** | 0,2 |
| `emergencia_impropia` | 63 % | 0,63 | | 1,0 | **0,4** | 0,6 |
| `emergencia_dana_tardia` | 58 % | 0,58 | | 0,8 | **0,35** | 0,55 |
| `plazo_corto` | 69 % | 0,69 | | 0,8 | **0,8** | 0,8 |
| `plazo_corto_un_dia` | 72 % | 0,36 | | 0,4 | **0,5** | 0,5 |
| `menor_cerca_umbral` | 46 % | 0,46 | | 0,3 | **0,55** | 0,55 |
| `menor_supera_umbral` | 71 % | 0,67 | | 0,6 | **0,65** | 0,65 |
| `menor_igual_umbral` | 100 % | 0,10 | | 0,1 | **0,05** | 0,05 |
| `fraccionamiento` | 67 % | 0,48 | 0,53 | 0,5 | **0,6** | 0,6 |
| `fraccionamiento_concentrado` | 55 % | 0,51 | | 0,5 | **0** | 0,6 |
| `fraccionamiento_vinculadas` | 58 % | 0,55 | | — | **0,55** | 0,55 |
| `modificacion_excesiva` | 22 % | 0,22 | | 0,8 | **0,2** | 0,2 |
| `prorroga_excesiva` | 2 de 5 | 0,40 | | 0,4 | **0,4** | 0,4 |
| `empresa_reciente` | 14 % | 0,14 | 0,00 | 0,3 | **0** | 0 |
| `empresa_reciente_sin_concurrencia` | 100 % | 1,00 | | 0,5 | **1,0 → 0,6** | 0,6 |
| `oferta_sin_baja` | 5 % | 0,05 | 0,00 | 0,2 | **0** | 0 |
| `oferta_sin_baja_ofertas_encima` | 69 % | 0,69 | | 0,6 | **0,7** | 0,7 |
| `oferta_sin_baja_unica_admitida` | 72 % | 0,72 | | 0,6 | **0,7** | 0,7 |
| `adjudicacion_sobre_presupuesto` | 31 % | 0,31 | | 0,8 | **0,3** | 0,3 |

**Ajustes de criterio sobre la fórmula:**
- **`empresa_reciente_sin_concurrencia`: 0,6, no 1,0.** Su precisión es del 100 % por construcción. El 86 % ponderado de la muestra son menores que suman 15.000 € en el primer año de la empresa; las adjudicaciones millonarias sin concurrencia (Termalismo, «Som de la Terreta», mascarillas) son pocas. Mientras no haya una validación externa, 0,6 la deja por encima de la empresa reciente sin más (0) y por debajo de la oferta única.
- **`empresa_reciente` y `oferta_sin_baja` a 0:** su resto (las alertas que no están en el subindicador) no tiene ninguna señal en la muestra. Pueden seguir en el portal como información, sin sumar a la puntuación.
- **`fraccionamiento_concentrado` a 0:** el subindicador no aporta precisión sobre el fraccionamiento básico en esta muestra (n ef. 23). Si se aplican F8 y se excluyen las ediciones anuales, conviene volver a medirlo.
- **Con las reglas propuestas aplicadas**, la misma fórmula daría: `plazo_corto` 1,0, `emergencia_dana_tardia` 1,0 en total (0,8 sobre la emergencia), `adjudicacion_sobre_presupuesto` 0,5, `negociado_sin_publicidad` 0,35, `oferta_sin_baja_ofertas_encima` 0,85 y `oferta_sin_baja_unica_admitida` 1,0 en total.

## Señales destacadas (para revisión humana)

1. **Presidencia de la Generalitat → Iron Stage SL.** Patrocinio de los festivales «Som de la Terreta» (5-10-2024), 2,8 M€ por negociado sin publicidad y tramitación urgente, a una sociedad constituida 235 días antes. Alertas: negociado, empresa reciente sin concurrencia.
2. **Conselleria de Servicios Sociales → Baños y Tratamientos Termales SL.** Termalismo Valenciano 2024-2027, 11,6 M€ por negociado sin publicidad a una sociedad constituida 280 días antes (el programa 2021-2023, 9,7 M€, también fue negociado).
3. **Departamento de Salud de Alcoy → ATASINC, Eladio Silvestre y Huerta Mayor.** Sigue el patrón de la revisión de menores: obras de 39.443–39.971 € repartidas entre tres constructoras con administradores comunes (154.100 € en un año; seis alertas de la muestra de vinculadas, en PLACSP y en REGCON).
4. **Consell Jurídic Consultiu.** Tres mantenimientos de software (Veeam, Fortinet y VMware) en enero y febrero de 2021 con el mismo patrón: la adjudicataria oferta exactamente el presupuesto y las otras dos ofertas lo superan (inadmisibles). Es el patrón de ofertas de acompañamiento, aunque los importes son pequeños; también lo tiene el Centro Sanitario Integrado de Buñol (3,7 M€, ganadora al 99,9 % y las otras dos por encima).
5. **Conselleria de Agricultura → Ecoaqua Colchones SL.** Retirada de colchones del ecoparque de Santa Pola por emergencia (900.000 €, 2022) a una sociedad constituida 231 días antes, justificada por una «tecnología patentada».

También: la Conselleria de Sanidad y Educación compraron mascarillas por emergencia a sociedades de 5–10 meses (Enviramat, 1,4 M€; JPOV, 3,05 M€); el IVIA encadena menores de 49.900 € al mismo proveedor (PCR digital y analizador genético en tres semanas); y la limpieza de edificios de Gandia se amplió un 61 % (4,5 M€) al incorporar el CD Grau.

## Limitaciones

- **Una sola persona** clasificó los 564 casos, con los datos de la sindicación y sin pliegos ni expedientes. El criterio es el de cada revisión original; las fronteras discutibles son las mismas (recurrente débil frente a objetos distintos; exclusividad frente a negociado sin causa).
- **Muestras de 20–30 casos:** los intervalos son anchos (±20 puntos). Las diferencias con la revisión original son claras en oferta única, fraccionamiento, supera, sobre presupuesto, modificación y negociado; en menor cerca del umbral y los subindicadores de emergencia los intervalos se solapan.
- **Los «antes» no son del todo comparables:** las revisiones originales usaron estratos por tipo de órgano y 45–50 casos, y algunos subindicadores no existían.
- **Los pesos** solo usan la precisión y una asociación débil con la Sindicatura (pocos contratos por categoría). No miden la gravedad económica ni la probabilidad de que una señal plausible sea, de hecho, una infracción.
- **El calendario de festivos** (19-3 y 24-6) sigue sin contrastar: dos de las 15 señales de plazo corto de un día dependen de él.

## Pesos ajustados con validación cruzada (12-12-2026)

`analysis/modelo_contratos.py` ajusta una regresión logística con L2 (C = 0,5) a las etiquetas de la Sindicatura (340 contratos, 206 con incidencia, 41 informes). La mide fuera de la muestra con validación cruzada agrupada por informe (5 particiones × 20 repeticiones), en las tablas `modelo_contratos_auc` y `modelo_contratos_coef`:

| Modelo | AUC fuera de la muestra | Diferencia (IC 95 % bootstrap) |
|---|---:|---|
| Puntuación publicada | 0,540 | — |
| Logística, alertas | 0,471 | −0,069 (−0,133 a −0,002) |
| Logística, alertas y contexto | 0,479 | −0,061 (−0,130 a 0,007) |
| Logística, contexto | 0,465 | −0,075 (−0,155 a 0,005) |

Ningún modelo ajustado mejora los pesos de las revisiones: con tan pocas etiquetas, y tan poco ligadas a las alertas, el ajuste aprende ruido. Se mantiene la puntuación. Con todos los datos, los coeficientes son positivos para la oferta única (0,78), el plazo un día corto, la oferta sin baja, la emergencia y el fraccionamiento concentrado, y negativos para el fraccionamiento básico (−0,34) y el menor cerca del umbral (−0,10). Esto coincide con lo que dicen las revisiones sobre la debilidad de esos dos patrones.

## Criterios de juicio de valor mayoritarios (diciembre de 2026)

`criterios_subjetivos` marca las licitaciones en las que los criterios de juicio de valor (tipo SUBJ) pesan más del 50 % en algún lote (art. 146.2 LCSP). Hasta ahora era informativo (peso 0) porque no se había revisado a mano.

**Muestra.** 30 alertas de las 1.833 del almacén, elegidas al azar con semilla 2026 y estratificadas por ámbito (autonómica, local y estatal en la Comunitat) y tipo de contrato (servicios, suministros, obras y otros), con asignación proporcional. Script: `analysis/revision_pesos/15_revision_criterios_subjetivos.py`. Clasificación: `data/raw/revisiones/revision_criterios_subjetivos.csv`. No se pudieron consultar los pliegos porque el cortafuegos de PLACSP bloquea el acceso automático; la clasificación usa solo los datos de la sindicación.

**Resultado.** 7 señales (2 claras y 5 moderadas) y 23 legítimos.

| Medida | Precisión | Wilson | Jeffreys | Peso por fórmula | Cota prudente |
|---|---:|---|---|---:|---:|
| Todas las alertas | 23 % (7/30) | 12–41 % | 11–40 % | 0,25 | 0,05 |
| Ponderada por estrato | 23 % | 12–41 % | 11–40 % | 0,25 | 0–0,05 |
| Moderadas a la mitad | 15 % | 6–32 % | 6–31 % | 0,10 | 0 |
| Depurada (regla de abajo), 15 casos | 47 % (7/15) | 25–70 % | 24–71 % | 0,45 | 0,25 |
| Depurada, moderadas a la mitad | 30 % | 13–55 % | 12–55 % | 0,30 | 0,05 |

**Falsos positivos (23).**
- **Artefactos de datos (7).**
  - En 3 casos los criterios sin lote (por ejemplo, la oferta técnica) y los criterios por lote (el precio) aparecen mezclados. El SQL los trata como lotes distintos, y el «lote» sin número queda con un 100 % de juicio de valor. Juntándolos, la cuota real es del 39 %, el 40 % y el 50 %.
  - En 2 casos hay criterios cuantificables codificados como SUBJ: «Criterios de valoración automática» con un 80 %, y plazas gratuitas y ratios.
  - En 2 casos el criterio no tiene contenido: «No hay licitación posterior» o «informes de los responsables» en un contrato basado en el acuerdo marco de combustibles.
- **Negociado sin publicidad (7).**
  - 5 son creaciones artísticas y comisariados del Consorcio de Museos.
  - 2 son emergencias de la DANA de la Diputación de Valencia.
  - Con un único invitado, «calidad artística» o «inmediatez» al 100 % es un criterio formal. El riesgo, si existe, es del procedimiento y ya lo miden `negociado_sin_publicidad` y `emergencia`.
- **Patrimoniales y privados (3).** Quiosco de un hospital, puestos de un mercado municipal y hogueras oficiales de Alicante.
- **Naturaleza del servicio (6).** Concurso de ideas con jurado, arquitectura (14 ofertas), planeamiento urbanístico, atención temprana, formación y coberturas audiovisuales.

**Señales (7).**
- **Claras.**
  - Obra de camino de Albatera: «Mejoras» 70 %, «Plazo» 20 % y precio 10 %. La constructora gana otras dos obras del órgano con la misma alerta.
  - Electrificación del puerto de Torrevieja (2,7 M€): obra con un 70 % de juicio de valor.
- **Moderadas.**
  - Dos contratos basados en acuerdos marco sin precio y con adjudicatario repetido: un ecógrafo con oferta única en Elche y una redacción de proyecto en Torrevieja con «Criterio 1/2/3».
  - Formación con pauta 80/20 en el Hospital Intermutual: la misma empresa gana 15 contratos más, 10 con esta alerta.
  - Servicios postales de Altea con criterios de arraigo, como tener oficina en el municipio.
  - Acuerdo marco de reactivos químicos de EGEVASA, 100 % juicio de valor y sin precio informado. Puede ser un fallo de los datos.

**Qué separa las señales** (Fisher bilateral; todo sale de la misma muestra, así que es exploratorio):
- **Regla de depuración.** Excluye el negociado sin publicidad, los concursos de proyectos, los contratos patrimoniales, privados y administrativos especiales, y los casos en los que la cuota corregida no supera el 50 %. Para corregir la cuota, los criterios sin lote se suman a cada lote y no cuentan los SUBJ cuya descripción dice «automático», «fórmula», «precio» o «económico».
  - Quedan 7 señales de 15 y no se excluye ninguna (p = 0,006).
  - En el universo quedan 1.042 de 1.833 alertas (57 %): 284 son artefactos, 420 negociados o concursos y 131 patrimoniales o privados.
- **Obras y suministros:** 4 señales de 8; servicios y otros: 3 de 22 (p = 0,06).
- **CPV de servicios intelectuales** (71, 72, 73, 79, 80, 85 y 92): 1 señal de 16 frente a 6 de 14 (p = 0,03). Casi coincide con la regla de depuración.
- **Adjudicatario que gana al menos otros dos contratos del mismo órgano:** 6 de 15 frente a 1 de 15 (p = 0,08). Dentro de la muestra depurada son 6 de 7 (Wilson 49–97 %), que equivalen a 439 de las 1.042 alertas del universo. Es la pista más fuerte, pero con 7 casos elegidos a posteriori.
- **La oferta única no separa:** 1 de 11, porque la mayoría son negociados de un único invitado.

**Propuesta (no aplicada).**
1. **Corregir el SQL del indicador.** Hay que sumar los criterios sin lote a cada lote numerado y descontar los SUBJ con descripción de fórmula o precio. Es un error de cálculo, no una cuestión de peso, y quita 284 alertas.
2. **El indicador general sigue en 0, como informativo.** Su cota prudente es de 0,05 y el peso por fórmula de 0,25, que baja a 0,10 si las moderadas cuentan la mitad.
3. **Nuevo subindicador `criterios_subjetivos_depurado` con un peso de 0,25.** Lo forman las alertas que pasan la regla de depuración. El peso es la cota prudente; la fórmula da 0,45, o 0,30 si las moderadas cuentan la mitad. En la muestra conserva las 7 señales y quita 15 legítimos.
4. **No fijar todavía un peso para el adjudicatario repetido.** Antes hay que medirlo en una muestra nueva de 30 alertas depuradas, sin solaparse con esta, y estratificada por repetición del adjudicatario.

**Limitaciones.**
- Una sola persona clasificó los casos, sin pliegos.
- Las moderadas (5 de 7) dependen de lecturas de los datos que el pliego podría desmentir. Por ejemplo, en EGEVASA el precio puede faltar solo en la sindicación.
- La regla y las condiciones salen de la misma muestra, así que la precisión depurada (47 %) está probablemente sobrestimada.

### Validación: adjudicatario que repite (diciembre de 2026)

La revisión anterior encontró que 6 de las 7 señales depuradas tenían un adjudicatario que repite en el órgano, pero la condición salió de la misma muestra. Aquí se mide con una muestra nueva. Script: `analysis/revision_pesos/16_revision_criterios_repite.py` (modos `muestra`, `contexto` y `csv`; `REV_DB` apunta a la copia del almacén). Clasificación: `data/raw/revisiones/revision_criterios_subjetivos_repite.csv`.

**Definición, fijada antes de muestrear.** Es la misma del script 15, que ya estaba formalizada. Una alerta repite si alguno de sus adjudicatarios (mismo NIF, no nulo) gana al menos otros dos contratos distintos del mismo órgano (`organo_id`). Cuentan contratos de cualquier tipo y fecha, sin ventana temporal. En SQL:

```sql
SELECT DISTINCT a.contrato_id
FROM alertas_contratos a
JOIN contratos c ON c.id = a.contrato_id
JOIN adjudicaciones ad ON ad.contrato_id = c.id
WHERE a.indicador = 'criterios_subjetivos_depurado' AND ad.adjudicatario_nif IS NOT NULL
  AND (SELECT count(DISTINCT c2.id)
       FROM adjudicaciones ad2 JOIN contratos c2 ON c2.id = ad2.contrato_id
       WHERE ad2.adjudicatario_nif = ad.adjudicatario_nif
         AND c2.organo_id = c.organo_id AND c2.id <> c.id) >= 2
```

**Universo.** Cumplen la condición 440 de las 1.045 alertas depuradas (42 %). Con una ventana de ±24 meses serían 361. Repiten sobre todo los suministros (141 de 222) y menos los servicios (250 de 661).

**Muestra.** Se excluyeron las 30 alertas ya revisadas (solo por `id`). Con semilla 2027 se tomaron al azar 30 alertas que repiten y 15 que no. La clasificación sigue las clases y subcausas de la revisión anterior, y la misma configuración recibe la misma clase. Por ejemplo, los contratos basados sin precio en la segunda fase son señal moderada, «No hay licitación posterior» es un criterio mal informado y un servicio intelectual en torno al 51 % es legítimo. La repetición se veía en el contexto, pero no bastaba para marcar una señal; solo dos notas se apoyan en ella (formación 80/20 de un hospital). Tampoco aquí se consultaron los pliegos.

| Grupo | Precisión | Wilson | Jeffreys | Peso por fórmula | Cota prudente (Wilson / Jeffreys) |
|---|---:|---|---|---:|---:|
| Repite (30) | 43 % (13/30; 1 clara y 12 moderadas) | 27–61 % | 27–61 % | 0,45 | 0,30 / 0,25 |
| No repite (15) | 40 % (6/15; 3 claras y 3 moderadas) | 20–64 % | 19–65 % | 0,40 | 0,20 / 0,15 |

- **Fisher:** OR = 1,15; p bilateral = 1,00 y unilateral (repite > no) = 0,55. **La pista no se replica.**
- **Sensibilidad.** Ninguna variante favorece a la repetición.
  - Sin las dos señales que dependen de la repetición: 37 % frente a 40 %.
  - Moderadas a la mitad: 23 % frente a 30 %.
  - Solo claras: 3 % frente a 20 % (p = 0,10).
  - Sin la familia de basados sin precio: 20 % frente a 40 %.
- **Qué explica las señales del grupo que repite.** 7 de las 13 son contratos basados en los acuerdos marco estatales de equipos sanitarios (ecógrafos, arcos quirúrgicos, resonancia y hemodinámica) con un 100 % de «criterios técnicos» y sin precio. Los grandes proveedores de electromedicina ganan muchos contratos en cada departamento de salud, así que la repetición acompaña a esa plantilla, pero no la explica. Las otras señales dependen de la plantilla de criterios del órgano y no del adjudicatario. Un ejemplo es el acuerdo marco municipal de obras de Torrevieja, con 70 % de juicio de valor: sale como señal en los dos grupos. En el grupo que no repite, por un adjudicatario ausente en los datos y una UTE con NIF propio cuya socia sí repite.
- **Por qué la definición es poco selectiva.** En órganos grandes (consellerias, departamentos de salud, Diputación de Alicante) casi cualquier proveedor habitual gana otros dos contratos. Por eso la condición marca el 42 % del universo.
- **Precisión del depurado con la muestra nueva**, ponderada por el tamaño de cada grupo: 41 % (Wilson 27–58 %, n efectivo 35). El peso por fórmula es 0,40 y la cota prudente 0,25. Confirma, con una muestra independiente, el peso de 0,25 de `criterios_subjetivos_depurado`, que la revisión anterior dio con la misma muestra que definió la regla.

**Propuesta (no aplicada).**
1. **No crear `criterios_subjetivos_repite`: incremento 0.** La diferencia entre grupos es de 3 puntos, a favor de la repetición, con p = 1. Las señales claras están en el grupo que no repite. La cota prudente del grupo que repite (0,25–0,30) apenas supera el peso que ya tiene el depurado. El SQL de arriba queda documentado por si una revisión futura, con pliegos, cambia la conclusión.
2. **Mantener `criterios_subjetivos_depurado` en 0,25.**
3. **Pista para una próxima revisión (exploratoria, de esta misma muestra).** Separar los contratos basados en acuerdos marco cuyo único criterio es técnico, sin precio (en esta muestra, 7 señales moderadas de 9 contratos basados sin precio; los otros 2 son pedidos de catálogo de material de oficina. En la anterior, 2 de 3). Antes hay que leer los pliegos de los acuerdos marco estatales de electromedicina: si fijan el precio en la primera fase, la ausencia de precio en la segunda es legítima.

**Limitaciones.** Una sola persona clasificó los casos, sin pliegos y viendo la repetición en el contexto, sin enmascarar. Además, 12 de las 19 señales son moderadas. Con 15 casos en el grupo que no repite, el intervalo es ancho (20–64 %).
