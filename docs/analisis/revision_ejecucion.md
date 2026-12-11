# Revisión de cuatro indicadores: plazo corto, modificación excesiva, empresa reciente y oferta sin baja

- **Código:** `analysis/revision_ejecucion.py`. Se ejecuta con `uv run python -m analysis.revision_ejecucion`.
- **Salida:** `data/raw/revisiones/ejecucion_muestra.csv` (fuera de git). Contiene los 180 casos de la muestra con su clase, subcausa, nota, evidencia y las reglas que los descartan.
- **Tests:** `tests/test_revision_ejecucion.py`.

## Resumen

| Indicador | Alertas | Señal plausible (muestra, IC 95 %) | Legítimo | Artefacto | Indeterminado | Tras las reglas básicas |
|---|---:|---|---:|---:|---:|---:|
| `plazo_corto` | 2.904 | **47 %** (32–63 %); la mitad, por un solo día | 40 % | 13 % | — | 1.522 |
| `modificacion_excesiva` | 814 | **6 %** (2–18 %) | 80 % | 11 % | 3 % | 70 |
| `empresa_reciente` | 3.985 | **13 %** (6–28 %) | 87 % | 0 % (0,7 % en el censo) | — | 3.862 (898 con las opcionales) |
| `oferta_sin_baja` | 5.370 | **5 %** (2–18 %) | 61 % | 6 % | 27 % | 2.291 (146 con las opcionales) |

Conclusiones por indicador:

- **`modificacion_excesiva` no mide modificados.** Tres de cada cuatro alertas son **prórrogas** (art. 29), no modificaciones del art. 205. La fórmula del indicador, además, divide entre `max(importe_final) − Σ modificaciones`, un denominador que falla con lotes y con registros repetidos. Con las reglas básicas pasa de 814 a 70 alertas.
- **`plazo_corto` es el más útil de los cuatro.** Casi la mitad de las alertas son incumplimientos reales del plazo. Hay que quitarle:
  - los contratos fuera de la LCSP: patrimoniales, préstamos e inmuebles;
  - los sumarios de suministros, cuyo mínimo legal es de 5 días hábiles;
  - los contratos basados en acuerdo marco;
  - las fechas erróneas.

  El 31 % de lo que queda falta por un solo día. Por otro lado, el indicador **se queda corto**: no aplica los 26 días de las obras ni los 30 de los contratos armonizados.
- **`empresa_reciente` empareja bien con el BORME.** La numeración del NIF lo confirma en el 98,7 % de los casos. El problema es otro: el 70 % de las alertas son contratos menores de pocos cientos o miles de euros. Las señales están en los contratos grandes adjudicados sin concurrencia (negociados) a sociedades de meses.
- **`oferta_sin_baja` se concentra en precios fijados por la administración.** Hay alertas por precio fijado (todas las ofertas iguales al presupuesto), por contratos basados en acuerdo marco y por presupuestos máximos de precios unitarios. La colusión solo es verosímil en un patrón concreto: la ganadora en el presupuesto y el resto por encima (29 casos), o la única oferta admitida en el presupuesto (67). En el 34 % de las alertas no hay datos de ofertas para distinguir un caso del otro.

**Errores de datos.** Los más relevantes son cuatro:

- registros de modificaciones duplicados: el 13 % de la tabla;
- prórrogas mezcladas con modificaciones;
- la fecha de publicación tomada de la última versión de la entrada o del anuncio previo;
- importes adjudicados registrados como el presupuesto, no como la oferta.

Ver el apartado [Errores de datos](#errores-de-datos-encontrados).

## Método

**Muestreo.** Es el mismo para los cuatro indicadores, siguiendo el modelo de `revision_sobre_presupuesto`:

- **Universo:** las alertas de `alertas_contratos`, una por contrato. `empresa_reciente` repite 7 contratos (ver errores).
- **Selección con certeza:** los **6 contratos de mayor importe** de cada indicador.
- **Selección aleatoria:** otros 39, en 12 estratos:
  - tipo de órgano: Generalitat, ayuntamiento u otros, con la función `tipo_organo` de la revisión anterior;
  - tamaño: por encima o por debajo de la mediana;
  - periodo: línea base o estudio, con corte el 1-7-2023.

  El reparto es proporcional, con un mínimo de 1 caso por estrato (2 si el estrato tiene 10 o más). Semilla `20261211`.
- **Pesos:** tamaño del estrato dividido entre los casos muestreados.
- **Intervalos:** IC de Wilson sobre el n efectivo de Kish, que es de 43 a 44 según el indicador.

**Rasgos.** Para cada alerta se leen **todas las versiones** de la entrada PLACSP, ordenadas por `updated` como instante. Los rasgos que se calculan son:

- **`plazo_corto`:**
  - fechas del anuncio de licitación (DOC_CN) en todas las versiones;
  - tipos de aviso y medio de publicación (DOUE);
  - días naturales y hábiles. Los hábiles son de lunes a viernes, sin festivos nacionales ni Viernes Santo;
  - plazo mínimo según el tipo de contrato, la regulación armonizada, el anuncio previo, el procedimiento sumario y la urgencia, incluida la urgencia por fondos PRTR;
  - sistema de contratación.
- **`modificacion_excesiva`:**
  - registros distintos;
  - prórroga, revisión de precios, modificación prevista o no prevista;
  - reconstrucción por lote: un registro sigue a otro si `importe_final − importe_modificación` coincide con el importe vigente.
- **`empresa_reciente`:**
  - NIF y hoja del BORME;
  - primera aparición del NIF en contratos y subvenciones;
  - fecha de constitución típica de los NIF de numeración vecina;
  - actos del BORME;
  - concurrencia;
  - lo adjudicado por el mismo órgano en el primer año de la empresa.
- **`oferta_sin_baja`:**
  - ofertas mínima y máxima sobre el presupuesto, con y sin IVA;
  - sistema de contratación;
  - motivo de adjudicación, por ejemplo «mejoras», «baja del x %» o «única oferta admitida»;
  - objeto.

**Clasificación.** Funciona en dos pasos:

1. `sugerir_*` propone una clase y una subcausa a partir de los rasgos.
2. Cada uno de los 180 casos se revisó a mano en la entrada completa. La nota y las correcciones están en `REVISION`.

El acuerdo entre la clasificación manual y la sugerida es del 93 % en `plazo_corto`, del 96 % en `modificacion_excesiva` y del 100 % en los otros dos. Las reglas se ajustaron durante la revisión: el acuerdo alto refleja ese ajuste y no es una validación independiente.

## Plazo corto (2.904 alertas)

| Clase / subcausa | n muestra | % ponderado (IC 95 %) | Estimado en 2.904 | Censo automático |
|---|---:|---|---:|---:|
| **Señal plausible** | 18 | 47 % (32–63 %) | 1.375 | 1.513 |
| · plazo insuficiente (falta más de un día) | 10 | 26 % (15–42 %) | 755 | 1.038 |
| · falta un solo día | 8 | 21 % (11–37 %) | 620 | 475 |
| **Legítimo** | 21 | 40 % (26–56 %) | 1.155 | 1.241 |
| · sumario de suministros (5 días hábiles, art. 159.6.a) | 9 | 21 % | 620 | 678 |
| · patrimonial o aprovechamiento al alza (fuera de la LCSP) | 6 | 16 % | 454 | 390 |
| · préstamo u operación de tesorería (art. 10) | 5 | 0,2 % | 5 | 44 |
| · Correos: adjudicación directa posible (art. 318) | 1 | 3 % | 76 | — |
| · basado en acuerdo marco, PRTR urgente, inmuebles, DANA, emergencia, anterior a la LCSP | 0 | — | — | 129 |
| **Artefacto de datos** | 6 | 13 % (6–27 %) | 375 | 150 |
| · la fecha es de una republicación, no del primer anuncio | 2 | 6 % | 183 | 83 |
| · sin anuncio de licitación: la fecha es de la adjudicación | 2 | 4 % | 114 | 51 |
| · presupuesto erróneo (44,5 M€ por una cubierta) o registro vacío | 2 | 3 % | 77 | — |
| · fin de ofertas el mismo día de la publicación | 0 | — | — | 16 |

**Primera versión o versión posterior.** La sospecha de la metodología se confirma solo en parte:

- En la mayoría de las alertas, la fecha es la del primer anuncio y la primera versión aparece «En plazo» ese mismo día.
- El problema está en el 3 % (83 alertas) cuya última versión ya no lista el DOC_CN original. Por ejemplo, la concesión del agua de El Verger se publicó el 4-9-2026 con el plazo ampliado al 23-11, pero el almacén toma la republicación del 16-11 y calcula 7 días.
- Pesa más el error inverso, que no genera alertas sino que las oculta (ver errores).

**Plazos por procedimiento.** El indicador mezcla un mínimo demasiado estricto con otros demasiado laxos:

- **Demasiado estricto:** exige 10 días naturales a todo el procedimiento sumario. Para los suministros (compras corrientes), la ley pide 5 días hábiles, que son unos 7 naturales. Es la causa del pico de alertas en 7 días.
- **Demasiado laxos:**
  - obras y concesiones por procedimiento abierto no armonizado: exige 15 días y la ley pide 26;
  - contratos armonizados: exige 15 y la ley pide 30, o 15 con anuncio previo o urgencia;
  - sumario de servicios u obras: exige 10 naturales y la ley pide 10 hábiles, unos 14 naturales.

  Con los mínimos correctos aparecerían unas **839 alertas nuevas** de obras y concesiones (entre 15 y 25 días). Habría hasta 2.611 contratos armonizados con 15 a 29 días; es una cota superior, porque el anuncio previo rebaja el mínimo a 15. Y 338 sumarios de servicios u obras con 10 a 12 días.
- **Urgencia y PRTR:** la urgencia declarada (`tramitacion_code = 2`) ya se excluye. Los contratos con fondos PRTR son urgentes por ley (art. 50 del RDL 36/2020) aunque en PLACSP figuren como ordinarios. Son 59 alertas: 49 cumplen con el plazo reducido a la mitad, 5 siguen siendo cortas y otras 5 tienen otra causa.

**Caso dudoso.** De las 1.513 señales, 475 (el 31 %) se quedan cortas por un solo día. Casi siempre son 14 días frente a 15: el órgano cuenta el día de publicación. Es un incumplimiento, pero de poca gravedad.

## Modificación excesiva (814 alertas)

| Clase / subcausa | n muestra | % ponderado (IC 95 %) | Estimado en 814 | Censo automático |
|---|---:|---|---:|---:|
| **Señal plausible** (modificados no previstos > 50 %) | 3 | 6 % (2–18 %) | 46 | 37 |
| **Legítimo** | 32 | 80 % (65–90 %) | 654 | 589 |
| · prórroga (art. 29) o continuidad hasta el nuevo contrato (art. 29.4) | 30 | 75 % (60–86 %) | 612 | 558 |
| · modificaciones previstas en el pliego (cada tipo dentro de su límite) | 1 | 2 % | 20 | 16 |
| · emergencia (ampliación de obras de emergencia, DANA) | 1 | 3 % | 22 | 15 |
| **Artefacto de datos** | 8 | 11 % (5–25 %) | 90 | 186 |
| · denominador `max(final) − Σ` o lotes: menos del 50 % sobre lo adjudicado | 5 | 6 % | 46 | 130 |
| · el mismo modificado registrado varias veces | 2 | 3 % | 22 | 18 |
| · el registro repite el importe adjudicado, o importes finales incoherentes | 1 | 3 % | 22 | 21 |
| · adjudicado simbólico (< 10 % del presupuesto o < 100 €: precio unitario) | 0 | — | — | 17 |
| **Indeterminado** (lote con prórroga o ampliación sin aclarar) | 2 | 3 % | 24 | 2 |

**Prórrogas y revisiones de precio.** En la tabla `modificaciones`, 4.536 de 10.452 registros (el 43 %, 285 M€) son prórrogas: lo dice la nota («PRÓRROGA», «MODIFICACION - PRORROGA», «continuidad», «art. 29.4»), o el registro amplía la duración sin hablar de modificar. Una prórroga de un año en un contrato de un año suma exactamente un 100 %: esa es la mediana del indicador. Las revisiones de precios (art. 103) apenas aparecen. Algunas notas, como «incrementos de los convenios colectivos», las presentan como modificaciones.

**Lo que no es un exceso legal.** El límite del 50 % (art. 205.2) se aplica a las modificaciones **no previstas**. Las previstas en el pliego (art. 204) tienen su propio límite del 20 %. Dos ejemplos:

- Gas de la Universitat Jaume I: suma un 59 %, repartido entre un 26 % previsto y un 33 % no previsto.
- Línea 10 de FGV: suma un 67 %, del que las no previstas son el 49,99 %.

Los dos cumplen, aunque en el límite.

## Empresa reciente (3.985 alertas)

| Clase / subcausa | n muestra | % ponderado (IC 95 %) | Estimado en 3.985 | Censo automático |
|---|---:|---|---:|---:|
| **Señal plausible** | 9 | 13 % (6–28 %) | 524 | 895 |
| · adjudicación sin concurrencia (negociado o una sola oferta) ≥ 15.000 € | 5 | 5 % | 184 | 128 |
| · menores que suman ≥ 15.000 € del mismo órgano en el primer año | 4 | 9 % | 340 | 767 |
| **Legítimo** | 36 | 87 % (72–95 %) | 3.461 | 3.064 |
| · sin materialidad: el contrato y lo adjudicado por el órgano en el primer año < 15.000 € | 27 | 70 % (53–83 %) | 2.794 | 2.753 |
| · gana en concurrencia (abierto o restringido con 2 o más ofertas) | 5 | 13 % | 516 | 207 |
| · adquirente de suelo, concesión o explotación (sociedad vehículo) | 4 | 4 % | 151 | 97 |
| · reestructuración (escisión, fusión o transformación en el BORME) | 0 | — | — | 7 |
| **Artefacto** (el NIF no corresponde a la hoja) | 0 | 0 % (0–8 %) | — | 26 |

**Emparejamiento con el BORME.** Es bueno. La prueba se apoya en que, desde 2019, la AEAT asigna los NIF de las sociedades por **series nacionales correlativas**: B40 y B42 en 2019, B01 en 2020, B06 en 2021, B10 en 2022, B13 en 2023, B19 en 2024, B21 y B22 en 2025, B26 en 2026. Para cada alerta se tomó la fecha de constitución de los diez NIF de numeración más próxima:

- la de la hoja casada difiere en una **mediana de 8 días**;
- el 95 % está a menos de 60 días y el 98,7 % a menos de un año.

Solo hay 26 artefactos (0,7 %):

- 12 NIF de otra época: por ejemplo, NIF de series valencianas B96–B98 de antes de 2019 casados con sociedades «constituidas» en 2022–2025. Son homónimos, o una sociedad antigua cuyo nombre se reutilizó.
- 13 NIF que ya contrataban más de 90 días antes de la constitución.
- 1 cooperativa (NIF F) casada con una SL homónima.

**Cambios de denominación.** No producen alertas falsas. Una sociedad antigua que cambia de nombre no tiene acto de «Constitución» en el BORME de 2019 en adelante, así que su hoja queda sin fecha de constitución. Las claves con más de una hoja ya se descartan en `cruce_empresas`.

**Fecha de referencia.** La fecha de constitución del BORME es la de **inscripción**. El NIF existe desde la escritura, unas semanas antes. Por eso 173 NIF aparecen antes de la constitución, casi todos con menos de 90 días de diferencia.

## Oferta sin baja (5.370 alertas)

| Clase / subcausa | n muestra | % ponderado (IC 95 %) | Estimado en 5.370 | Censo automático |
|---|---:|---|---:|---:|
| **Señal plausible** | 2 | 5 % (2–18 %) | 291 | 96 |
| · única oferta admitida, en el presupuesto | 2 | 5 % | 291 | 67 |
| · ganadora en el presupuesto y las demás por encima (inadmisibles) | 0 | — | — | 29 |
| **Legítimo** | 26 | 61 % (45–75 %) | 3.267 | 2.528 |
| · precio fijado: todas las ofertas en el presupuesto, o se compite en mejoras, plazo o garantía | 11 | 29 % (17–44 %) | 1.533 | 980 |
| · basado en acuerdo marco o SDA | 7 | 17 % | 894 | 849 |
| · presupuesto máximo de precios unitarios: ofertas como % de baja o precios unitarios | 4 | 10 % | 539 | 593 |
| · canon o concesión, préstamo (el precio es el principal) o compra de inmueble | 4 | 6 % | 300 | 106 |
| **Artefacto**: hubo ofertas más bajas, pero el importe registrado es el presupuesto | 6 | 6 % (2–19 %) | 341 | 388 |
| **Indeterminado** | 11 | 27 % (16–43 %) | 1.472 | 2.358 |
| · sin ofertas mínima y máxima, y motivo genérico | 9 | 22 % | 1.194 | 1.848 |
| · gana la oferta más cara por puntuación (calidad) | 2 | 5 % | 278 | 449 |

**¿Se concentra en precios fijados por la administración?** Sí. En las 2.071 alertas con ofertas registradas, el reparto es este:

| Patrón | Alertas | % de las 2.071 |
|---|---:|---:|
| Todas las ofertas iguales al presupuesto | 890 | 43 % |
| Gana una oferta en el presupuesto aunque las hubo más baratas | 449 | 22 % |
| Hubo ofertas más bajas, pero el importe registrado es el presupuesto | 274 | 13 % |
| Precios unitarios | 214 | 10 % |
| Ganadora en el presupuesto y el resto por encima | 29 | 1,4 % |

El último es el patrón de ofertas de acompañamiento de la OCDE. El motivo de adjudicación confirma el precio fijado («Mejora III, Mejora IV…», «mejor oferta sin coste adicional», «reducción del plazo y ampliación de la garantía»).

## Señales plausibles destacadas (para revisión humana)

Los adjudicatarios se omiten: algunas denominaciones contienen nombres de personas.

| Indicador | Órgano | Objeto | Importe | Indicio | Enlace |
|---|---|---|---:|---|---|
| plazo | Reciplasa (residuos) | Suministro e instalación de equipos para la planta de tratamiento (armonizado) | 2,24 M€ | 14 días frente a 30 | [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=Ym9BNZq73fRVq4S9zvaQpQ%3D%3D) |
| plazo | Instituto Municipal de Cultura de Torrevieja | Gestión del Teatro Municipal, el Auditorio y los Museos Flotantes (armonizado) | 2,29 M€ | 12 días frente a 30 | [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=uvO2vDbpF%2BxrSd8H4b2soA%3D%3D) |
| plazo | Ayto. de Oropesa del Mar | Salvamento y socorrismo en las playas | 2,24 M€ | 9 días frente a 15 | [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=4FB1wxRgvxycTfjQf3USOg%3D%3D) |
| plazo | Aeropuerto de Castellón S.L. | Seguridad y vigilancia (armonizado) | 2,02 M€ | 9 días desde el anuncio de licitación (13 desde la fecha del almacén); mínimo 15 | [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=JMI6AixxvQjN3k3tjedSGw%3D%3D) |
| modificación | Consorcio del Plan Zonal de Residuos 5 (V4) | Construcción y explotación de la planta de residuos orgánicos (concesión de 2015) | 48,9 M€ | Cuatro modificados encadenados hasta 80,8 M€ (+65 %) | [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=zkOlqKbIOiOrz3GQd5r6SQ%3D%3D) |
| modificación | Ayto. de Gandia | Limpieza de edificios, colegios e instalaciones deportivas | 7,43 M€ | +68 %, sobre todo por incorporar el Centro Deportivo del Grau (+4,5 M€) | [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=vhxasp%2Fram1vYnTkQN0%2FZA%3D%3D) |
| modificación | FGV | Tres contratos de dirección de obra y asistencia técnica | 0,19–0,77 M€ | +75 %, +79 % y +124 % con «modificaciones no previstas» | [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=qGpysMyOc6umq21uxhbaVQ%3D%3D) |
| modificación | Conselleria de Hacienda | Reforma del edificio de la plaza Juez Borrull, 10 (Castellón) | 12,0 M€ | Dos series de importes finales incompatibles: +36 % (16,3 M€) o +137 % (28,4 M€). Hay que aclarar cuál es la real. | [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=8%2FtTxC5NSKWXQV0WE7lYPw%3D%3D) |
| empresa | Conselleria de Servicios Sociales | Programa «Termalismo Valenciano 2024-2027» | 11,6 M€ | Negociado sin publicidad con una SL de 3.000 € de capital constituida 9 meses antes | [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=Rs5ZeNHL6EqExvMJXBMHHQ%3D%3D) |
| empresa | Presidencia de la Generalitat | Patrocinio del festival «Som de la Terreta» | 2,8 M€ | Negociado sin publicidad con una sociedad constituida 8 meses antes | [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=8Bt%2BpHk%2BKYx9Zh%2FyRJgM8w%3D%3D) |
| empresa | Conselleria de Sanidad | 400.000 batas quirúrgicas (junio de 2020) | 0,76 M€ | Sociedad constituida 3 semanas antes, en plena COVID; también mascarillas FFP2 de Educación (3,1 M€) y de Sanidad (0,94 M€) a sociedades de 2020 | [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=BGJKSpLi0iGmq21uxhbaVQ%3D%3D) |
| oferta | D. G. de Gestión Económica (Sanidad) | Reforma y ampliación del Centro Sanitario Integrado de Buñol | 3,72 M€ | Gana en el presupuesto; las otras dos ofertas lo superan (hasta ×1,12) | [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=eu89ZJaXvpCcCF8sV%2BqtYA%3D%3D) |
| oferta | D. G. de Tecnologías de la Información | Ordenadores portátiles y de sobremesa (restringido) | 2,10 M€ | Gana en el presupuesto; las demás, por encima | [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=K5w5o9d6JTvkY6rls5tG9A%3D%3D) |
| oferta | Ayto. de Llíria | Intervención en el BIC Santuario y Termas Romanas de Mura | 1,41 M€ | Gana en el presupuesto; la otra oferta, ×1,04 | [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=0537ZMB9gKA%2B1TMyIiZmzw%3D%3D) |
| oferta | FGV | Revisión R3 de bogies de la serie 3800 | 3,72 M€ | Única oferta admitida, por el importe del presupuesto | [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=FkJZ0FjTy1DIGlsa0Wad%2Bw%3D%3D) |

## Reglas propuestas

Cada regla está en `REGLAS` del módulo, con su función sobre los rasgos y su implementación propuesta. Las «básicas» no pierden ninguna señal plausible de la muestra. Las «opcionales» descartan casos de poca gravedad o sin información; conviene **rebajarles el peso** más que eliminarlas.

| Regla | Tipo | Qué descarta | Muestra: descarta | Muestra: señales perdidas | Total: descarta |
|---|---|---|---:|---:|---:|
| P1 sin anuncio de licitación | básica | Sin DOC_CN, solo anuncio previo, o fin de ofertas el día de la publicación | 2 | 0 | 71 |
| P2 fecha del primer anuncio | básica | Contado desde el primer DOC_CN de todas las versiones, cumple | 2 | 0 | 83 |
| P3 basado, fuera de la LCSP o emergencia | básica | Basados en acuerdo marco o SDA, patrimoniales, préstamos, inmuebles, emergencias y anuncios anteriores al 9-3-2018 | 13 | 0 | 546 |
| P4 sumario de suministros | básica | Mínimo de 5 días hábiles (unos 7 naturales) | 9 | 0 | 685 |
| P5 PRTR | básica | Plazos a la mitad (art. 50 del RDL 36/2020) | 1 | 0 | 52 |
| P6 falta un día | opcional | Plazo = mínimo − 1 | 14 | 8 (leves) | 627 |
| **Plazo: todas las básicas** | | | **24** | **0** | **1.382 → quedan 1.522** |
| M1 denominador | básica | Σ de las modificaciones distintas / importe adjudicado del contrato o del lote ≤ 50 % | 7 | 0 | 149 |
| M2 sin prórrogas | básica | Sin prórrogas ni revisiones de precio, ≤ 50 % | 38 | 0 | 710 |
| M3 registros incoherentes | básica | Repite el adjudicado, adjudicado simbólico, o la cadena coherente ≤ 50 % | 2 | 0 | 59 |
| M4 previstas | opcional | Las no previstas ≤ 50 % | 40 | 0 | 727 |
| M5 emergencias | opcional | Emergencia o DANA | 2 | 0 | 36 |
| **Modificación: todas las básicas** | | | **39** | **0** | **744 → quedan 70** |
| E1 NIF anterior | básica | El NIF ya contrataba más de 90 días antes de la constitución | 0 | 0 | 14 |
| E2 NIF de otra época | básica | La numeración del NIF no casa con la fecha (> 1 año) | 0 | 0 | 14 |
| E3 forma ≠ NIF | básica | SL↔B, SA↔A, cooperativa↔F | 0 | 0 | 1 |
| E4 compraventas y concesiones | básica | Patrimoniales, al alza o inmuebles | 4 | 0 | 97 |
| E5 concurrencia | opcional | Abierto o restringido con 2 o más ofertas | 8 | 0 | 250 |
| E6 materialidad | opcional | El contrato y lo adjudicado por el órgano en el primer año < 15.000 € | 27 | 0 | 2.882 |
| **Empresa: todas** | | | **36** | **0** | **3.087 → quedan 898** |
| O1 precio fijado | básica | Oferta mínima ≈ máxima ≈ presupuesto (con o sin IVA) | 7 | 0 | 904 |
| O2 basado en acuerdo marco | básica | `sistema_contratacion_code` 3 o 4 | 7 | 0 | 949 |
| O3 ofertas más bajas | básica | Oferta mínima < presupuesto: el importe registrado no es la oferta | 10 | 0 | 1.032 |
| O4 fuera de la LCSP o al alza | básica | Tipos al alza, préstamos, inmuebles | 4 | 0 | 106 |
| O7 motivo | básica | El motivo habla de baja sobre precios unitarios o de mejoras, garantía o plazo | 7 | 0 | 540 |
| O5 precios unitarios en el objeto | opcional | Suministros sucesivos, energía, combustible, reactivos… | 9 | 0 | 793 |
| O6 sin datos de ofertas | opcional | Sin oferta mínima registrada | 26 | 0 | 3.237 |
| **Oferta: todas las básicas** | | | **32** | **0** | **3.079 → quedan 2.291** |

### Integración en `analysis/indicadores/contratos.py`

1. **`plazo_corto`.** Hay que cambiar tres cosas:
   - **Fecha de publicación.** Hace falta una columna nueva en `contratos`: `fecha_anuncio_licitacion`, el mínimo de las fechas DOC_CN de **todas** las versiones. No debe caer en DOC_PIN, DOC_CD ni en otros avisos.
   - **Mínimos por procedimiento.** El SQL quedaría así, con `sistema_contratacion_code` como columna nueva:

     ```sql
     CASE
       WHEN procedimiento = 'Abierto' AND sujeto_regulacion_armonizada = 'true' THEN 30  -- 15 con anuncio previo
       WHEN procedimiento = 'Abierto' AND tipo_contrato IN ('Obras', 'Concesión de Servicios', 'Concesión de Obras') THEN 26
       WHEN procedimiento = 'Abierto' THEN 15
       WHEN coalesce(valor_estimado, presupuesto_sin_iva) < CASE WHEN tipo_contrato = 'Obras' THEN 80000 ELSE 60000 END
         THEN CASE WHEN tipo_contrato = 'Suministros' THEN 7 ELSE 14 END  -- 5 y 10 hábiles
       WHEN tipo_contrato = 'Obras' THEN 20 ELSE 15
     END  -- la mitad si es urgente o PRTR
     ```

   - **Exclusiones:**

     ```sql
     AND tipo_contrato <> 'Patrimonial'
     AND coalesce(sistema_contratacion_code, '0') NOT IN ('3', '4')
     AND tramitacion_code IS DISTINCT FROM '3'
     AND fecha_publicacion >= DATE '2018-03-09'
     AND NOT regexp_matches(objeto, 'préstamo|operación de tesorería|...', 'i')
     ```

   Al aplicar los mínimos legales completos, el indicador **sube** en lugar de bajar: las alertas nuevas de obras, concesiones y contratos armonizados superan a las que se quitan. Conviene un peso de 0,4 para «falta un día» y de 0,8 para el resto.
2. **`modificacion_excesiva`.** Hay que sustituir la fórmula:

   ```sql
   WITH m AS (SELECT DISTINCT contrato_id, contrato_id_1, importe_modificacion_sin_iva,
                     importe_final_sin_iva, nota, duracion_modificacion FROM modificaciones),
   mod AS (SELECT contrato_id, sum(importe_modificacion_sin_iva) AS s FROM m
           WHERE NOT regexp_matches(coalesce(nota, ''), 'pr[oòó]rr?[oò]?g|continuidad|art\.? ?29', 'i')
             AND NOT (try_cast(duracion_modificacion AS DOUBLE) > 0
                      AND NOT regexp_matches(coalesce(nota, ''), 'modific|ampliar|incremento|no previst', 'i'))
           GROUP BY 1)
   SELECT contrato_id, 100 * s / c.importe_adjudicacion_sin_iva
   FROM mod JOIN contratos c ON c.id = contrato_id
   WHERE c.importe_adjudicacion_sin_iva >= greatest(100, 0.1 * c.presupuesto_sin_iva)
     AND 100 * s / c.importe_adjudicacion_sin_iva > 50
   ```

   Para contar por lote hace falta el `ContractID` de cada resultado en una tabla de resultados. Las prórrogas deberían ir a un indicador propio: la suma de prórrogas sobre la duración inicial y el límite de 5 años del art. 29.
3. **`empresa_reciente`.** El emparejamiento es correcto. Lo que falta es materialidad y control del NIF:
   - añadir E1–E3 como verificación del NIF: hace falta la referencia de la numeración, que el módulo construye en `ContextoEmpresas`;
   - exigir importe ≥ 15.000 €, o la suma de lo adjudicado por el órgano en el primer año;
   - subir el peso cuando no hay concurrencia: negociado o una sola oferta.
4. **`oferta_sin_baja`.** Hacen falta tres columnas nuevas en `contratos`: `oferta_minima`, `sistema_contratacion_code` y `motivo_adjudicacion`. Con ellas se aplican O1–O4 y O7. Lo que queda debería **sustituirse** por dos indicadores más específicos:
   - ganadora en el presupuesto y las demás por encima;
   - única oferta admitida, por el importe del presupuesto.

   Las alertas sin datos de ofertas (1.848) no se pueden distinguir de un precio fijado: el indicador no debería puntuarlas.

## Errores de datos encontrados

1. **Modificaciones duplicadas, y prórrogas tratadas como modificaciones** (`warehouse/build.py`, tabla `modificaciones`).
   - **Duplicados.** El 13 % de los registros (1.382 de 10.452, 25,4 M€) repite otro registro con el mismo contrato, importe e importe final. Es el mismo problema de los resultados duplicados: PLACSP vuelve a publicar el registro en versiones posteriores, o lo publica una vez por lote o empresa.
   - **Prórrogas.** El 43 % de los registros (285 M€) son prórrogas.
   - **Denominador.** El indicador calcula `max(importe_final) − Σ importe_modificación`. Ese valor solo es el precio inicial si hay un único lote, `importe_final` es acumulado y no hay registros repetidos. Con varios lotes da porcentajes del 3.225 % (limpieza de centros docentes, 28,6 M€: en realidad un 15 %).
   - **Orden.** Los registros no vienen en orden cronológico.
   - Hay **importes finales incoherentes**, como un final menor que el adjudicado más la modificación, y registros cuyo «importe de modificación» es el adjudicado completo.
2. **Fecha de publicación** (`ingest/placsp.py`, `parse_entry`). Es el primer DOC_CN, DOC_PIN o DOC_CD de **la última versión**; si no hay ninguno, la de cualquier aviso. Esto produce tres errores:
   - **1.754 licitaciones** (el 1,5 %) tienen una fecha posterior al primer anuncio, porque la última versión ya no lista el DOC_CN original. La mediana es de 3 días, pero hay casos de meses. Genera 83 alertas falsas de plazo corto.
   - **1.491 licitaciones** tienen una fecha **anterior** al anuncio de licitación porque toman el anuncio previo (DOC_PIN) o la publicación de los pliegos (DOC_CD). La mediana es de 22 días. Esto **oculta** unas 187 alertas de plazo corto.
   - **29.223 licitaciones** no tienen DOC_CN. La fecha que reciben es la de la adjudicación o la formalización: 51 alertas.

   La corrección es tomar el mínimo DOC_CN de todas las versiones y dejar nulo el resto. Afecta también a cualquier análisis por fecha de publicación.
3. **Importe adjudicado igual al presupuesto, no a la oferta.** Hay 388 alertas de `oferta_sin_baja` en las que las ofertas registradas son todas menores que el presupuesto, pero el importe adjudicado es el presupuesto. Ejemplos: los contratos de transporte por carretera de la Generalitat (58–98 M€, ofertas de 0,72 a 0,97) y la red ferroviaria del Puerto de Valencia. Es un presupuesto máximo o un error de registro. En cualquier caso, la «baja» calculada con `importe_adjudicacion_sin_iva` no es fiable.
4. **Posible infravaloración del importe adjudicado.** La corrección de los resultados duplicados toma el máximo por lote. Cuando los resultados no tienen lote pero sí adjudicatarios e importes distintos, y no es un acuerdo marco, queda solo uno. Afecta a 228 contratos, con una cota superior de 46 M€; parte son cuotas de UTE y estarían bien. Ejemplo: la telefonía de un ayuntamiento, con tres partidas de 8.376, 3.996 y 2.869 € de las que solo cuenta la mayor.
5. **Filas repetidas en `alertas_contratos`.** `empresa_reciente` repite 7 contratos y `fraccionamiento` repite 1.090 filas (86.747 filas para 85.657 contratos). La puntuación no se ve afectada, porque `riesgo_contratos` usa `DISTINCT`, pero los recuentos por indicador sí.
6. **Presupuestos erróneos.** Por ejemplo, la cubierta de la escuela de música de Les Coves de Vinromà figura con 44,5 M€ en todas las versiones (serían unos 44.489 €). Es la mayor alerta de `plazo_corto` y lo calcula como procedimiento simplificado ordinario cuando es sumario.

## Limitaciones

- **La clasificación es de una sola persona**, con los datos de la sindicación. No se consultaron pliegos ni actas.
- **Los juicios legales tienen supuestos:**
  - el sumario de 5 días hábiles exige «compras corrientes de bienes disponibles en el mercado»: se ha concedido a todos los suministros;
  - los poderes adjudicadores que no son Administración (Aena, Correos, empresas públicas) tienen reglas propias por debajo de ciertos importes (art. 318).
- **El umbral de materialidad de `empresa_reciente` (15.000 €) es una elección.** No es un criterio legal: un contrato menor pequeño a una sociedad nueva sigue siendo un patrón real, solo que no merece revisión prioritaria.
- **Las muestras son de 45 casos.** Las clases raras tienen intervalos anchos. Las cifras del «censo automático» aplican las reglas a todas las alertas y son más estables, pero dependen de que las reglas acierten.
- **Las alertas se reconstruyen desde el almacén actual.** Si se reconstruye el almacén, la muestra cambia (se ordena por `id`) y `preparar_indicador` fallará con los casos sin revisar.

## Integración (diciembre de 2026)

**Almacén** (`warehouse/build.py`):
- **Fecha de publicación (error 2).** No hace falta volver a parsear PLACSP: `contratos_raw` tiene los avisos de todas las versiones. `fecha_anuncio_licitacion` es el primer DOC_CN de todas ellas, y `fecha_publicacion` pasa a ser esa fecha cuando existe (corrige las 1.754 licitaciones con fecha posterior y las 1.491 con fecha anterior al anuncio). Las 29.223 licitaciones sin DOC_CN conservan la fecha anterior en `fecha_publicacion`, pero no tienen `fecha_anuncio_licitacion` y `plazo_corto` no las evalúa (P1). Se añaden `con_anuncio_previo` (algún DOC_PIN) y `publicado_doue` (DOC_CN en el DOUE).
- **Modificaciones (error 1).** Un registro por contrato, importe de modificación e importe final (sin importes: también por nota y duración): de 10.452 a 9.063 registros y de 1.252 a 1.091 M€. Las marcas `es_prorroga` (3.601 registros, 285 M€) y `es_revision_precios` (48) siguen las reglas de `es_prorroga` y `RE_REVISION` de la revisión.
- **Oferta mínima y motivo.** `oferta_minima` (mínima de los resultados) y `motivo_resultado` (ver `revision_procedimientos.md`).
- **Resultados sin lote (error 4).** Cuando los resultados no tienen lote y son de adjudicatarios distintos con importes distintos, se suma el máximo de cada adjudicatario, salvo en los acuerdos marco o SDA (el importe es el techo de cada proveedor) y si el mayor es la suma de los demás (la UTE y las cuotas de sus empresas). En la muestra eran casi siempre contratos distintos agrupados en una entrada: menores de una campaña de publicidad, actuaciones de emergencia, ponentes de un curso. El total adjudicado sube 51 M€ en las licitaciones y 0,9 M€ en los menores.
- **Filas repetidas (error 5).** `alertas_contratos` tiene una fila por contrato e indicador.

**Indicadores** (`analysis/indicadores/contratos.py` y `analysis/indicadores/empresas.py`):
- `plazo_corto`: P1–P5 y los mínimos legales propuestos, con días hábiles (lunes a viernes sin festivos nacionales fijos) en el sumario. **Cambio respecto a la propuesta:** en los armonizados el plazo de 30 días cuenta desde el envío al DOUE, que no está en los datos. El perfil no puede publicar el anuncio antes que el DOUE (art. 135 LCSP), que tarda hasta 5 días: con el mínimo de 30 desde PLACSP salían unas 2.500 alertas de 27 a 29 días, casi todas por ese desfase. Se exigen 25 días desde PLACSP (10 con anuncio previo o urgencia). P6 (opcional) pasa al subindicador **`plazo_corto_un_dia`**, con peso 0,4.
- `modificacion_excesiva`: M1 y M2, y de M3 el registro que repite el importe adjudicado y el adjudicado simbólico. La reconstrucción de cadenas por lote no se aplica (hace falta el `ContractID` de cada resultado). M4 y M5 (opcionales) no se aplican.
- `empresa_reciente`: E1 (con la primera aparición del NIF en los contratos), E2 (con la tabla `nif_bloques`: año de cada prefijo de NIF calibrado con el BORME, la misma aproximación de `revision_subvenciones.md`, solo para constituciones desde 2020), E3 y E4. El peso baja a 0,3 y se añade **`empresa_reciente_sin_concurrencia`** (peso 0,5): sin concurrencia (negociado, una oferta o menor) y con al menos 15.000 € del contrato o de lo adjudicado por el órgano en el primer año (E5 y E6 al revés).
- `oferta_sin_baja`: O1–O4 y O7 con las columnas nuevas; el peso baja a 0,2. Los dos patrones propuestos son subindicadores: **`oferta_sin_baja_ofertas_encima`** y **`oferta_sin_baja_unica_admitida`** (peso 0,6). O5 y O6 no se aplican.

**Efecto real:**

| Indicador | Antes | Después | Importe antes | Importe después |
|---|---:|---:|---:|---:|
| `plazo_corto` | 2.904 | **2.518** | 806 M€ | 548 M€ |
| `plazo_corto_un_dia` (nuevo, 0,4) | — | 848 | — | 73 M€ |
| `modificacion_excesiva` | 814 | **96** | 919 M€ | 127 M€ |
| `empresa_reciente` | 3.985 | **3.855** | 87 M€ | 61 M€ |
| `empresa_reciente_sin_concurrencia` (nuevo, 0,5) | — | 905 | — | 38 M€ |
| `oferta_sin_baja` | 5.370 | **2.308** | 2.102 M€ | 583 M€ |
| `oferta_sin_baja_ofertas_encima` (nuevo, 0,6) | — | 29 | — | 8,8 M€ |
| `oferta_sin_baja_unica_admitida` (nuevo, 0,6) | — | 58 | — | 8,1 M€ |

`plazo_corto` cambia de composición más que de tamaño: se van los sumarios de suministros, los basados y las fechas erróneas, y entran unas 1.000 obras y concesiones con 15 a 25 días y sumarios de servicios con menos de 10 días hábiles. Las cifras del resto cuadran con la revisión (96 modificaciones frente a las 70 previstas, porque no se reconstruyen las cadenas por lote; 3.855 empresas frente a 3.862; 2.308 ofertas sin baja frente a 2.291).

### Prórrogas y modificaciones por lote (diciembre de 2026)

**No hacía falta volver a parsear PLACSP.** `ingest/placsp.py` ya extraía el `ContractID` de cada resultado (`cac:Contract/cbc:ID`, campo `contrato_id` del resultado) y de cada modificación (`cbc:ContractID`), y las entradas crudas (`data/raw/placsp/cv/*/*.jsonl.gz`) los tienen. El almacén los perdía: el `unnest` de las modificaciones renombraba el de la modificación a `contrato_id_1` y los resultados no se guardaban.

**Almacén** (`warehouse/build.py`):
- tabla **`resultados`** (649.051 filas): un resultado por lote y adjudicatario de la última versión, con `lote`, `resultado_code`, `numero_contrato` (ContractID), importes, NIF y fechas de formalización e inicio;
- `modificaciones.numero_contrato` (antes `contrato_id_1`), `duracion_modificacion_meses` y `duracion_final_meses`;
- `contratos.duracion_meses` (duración prevista; macro `meses`, que convierte ANN, MON y DAY).

El ContractID solo identifica el lote en una parte de los casos: de 12.615 contratos con varios lotes, 4.255 tienen un número distinto por lote y 3.802 uno solo para todos. 8.383 de los 9.063 registros de modificación tienen un ContractID que aparece en algún resultado.

**`modificacion_excesiva` por lote** (`analysis/indicadores/modificaciones.py`). En los contratos con dos o más lotes, cada registro se asigna a un lote: por el ContractID si identifica un solo lote; si no, encadenando importes (`importe_final − importe_modificación` igual al importe vigente del lote, como `cadenas_por_lote` de la revisión). Los lotes de menos de 100 € o del 1 % del contrato (precios unitarios) no sirven de base. Si todos los registros con importe se asignan (665 de 737 contratos), el valor es el porcentaje modificado del lote más modificado; si solo se asignan algunos y lo encadenado no pasa del 50 %, el contrato se descarta (M3). Resultado: de 96 a **111** alertas (127 → 143 M€). Contra lo que esperaba la revisión, el cálculo por lote añade más alertas de las que quita: con el porcentaje ya calculado sobre el adjudicado (M1) y sin duplicados, apenas quedaban cadenas incoherentes, y repartir el importe por lotes destapa lotes modificados más de un 50 % dentro de contratos que en conjunto no lo estaban.

**`prorroga_excesiva`** (nuevo, peso 0,4; LCSP art. 29.4). Servicios y suministros de prestación sucesiva cuya duración con prórrogas supera 5 años más los 9 meses de continuidad del último párrafo del art. 29.4 (69 meses). Las duraciones de PLACSP tienen muchos errores: solo en el 70 % de los casos la duración final de la prórroga es la inicial más las prórrogas, y abundan las duraciones en días anotadas como meses (prórrogas de «576 meses»). Por eso se estima la duración total de tres formas —inicial + Σ prórrogas distintas, la mayor duración final y la inicial × (1 + Σ importes de las prórrogas / adjudicado)—, se descartan las estimaciones de más de 15 años y se exige que dos de ellas superen el límite. Se excluyen los contratos con duración inicial de más de 5 años (inversión que recuperar o mantenimiento con la compra, art. 29.4) y los servicios a las personas (CPV 85, continuidad asistencial). Salen **5** contratos (0,5 M€); con una sola estimación saldrían 51, casi todos errores de unidad. La suma de prórrogas sobre la duración inicial no se usa: la LCSP, a diferencia del TRLCSP, no limita la prórroga al plazo inicial.

**Pendiente:** las prórrogas que PLACSP registra sin duración ni importe no se pueden medir; la prórroga tácita o no prevista en el pliego (art. 29.2) exigiría leer el pliego.

### Festivos y matices (diciembre de 2026)

**Días hábiles del sumario.** El cómputo usa ahora `config/festivos_cv.yaml` (generada por `analysis/indicadores/festivos.py`): festivos nacionales fijos, Viernes Santo y Lunes de Pascua (Pascua calculada) y los autonómicos 19/3, 24/6 y 9/10, de 2018 a 2027. No se han podido contrastar uno a uno con los calendarios oficiales: el 19/3 y el 24/6 no fueron festivos todos los años y no están los traslados de festivos en domingo ni los locales. Efecto: `plazo_corto` pasa de 2.518 a **2.557** alertas y `plazo_corto_un_dia` de 848 a **1.155**. Unas 160 de las de un día corto tienen en su plazo un 19/3 o un 24/6 laborable: si ese año no fue festivo, la alerta sobra. Contrastar la tabla con los decretos del Consell es el siguiente paso.

**Matices.** Las reglas opcionales siguen sin excluir alertas. La tabla `matices_contratos` (`analysis/indicadores/contratos.py`, `_MATICES`) guarda las que cumple cada alerta y el portal las muestra en la columna «A tener en cuenta» del listado de contratos con alertas: M4 (alguna modificación dice estar prevista en el pliego: 11), M5 (emergencia o DANA: 31), O5 (precios unitarios: 211) y O6 (sin oferta mínima registrada: 2.205).
