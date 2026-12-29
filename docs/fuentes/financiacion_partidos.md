# Fuentes para estudiar la financiación de los partidos en la Comunitat Valenciana

- **Fecha:** 13-12-2026.
- **Actualización del 27 de diciembre de 2026.** El inventario original documenta la viabilidad en la fecha del estudio. Los cruces ya implementados se consultan en [Financiación de los partidos](https://bbotella.github.io/observatorio-gasto-valenciano/partidos), [el análisis](../analisis/financiacion_partidos.md) y [el seguimiento anual de dotaciones](series_portal.md#dotaciones-a-grupos-políticos).

Se aplican las reglas del resto del observatorio:
- se respeta robots.txt, incluidas las directivas para agentes de IA;
- no se usan gvaoberta.gva.es ni www.gva.es;
- no se publican datos de personas físicas: los donantes particulares solo se usan en análisis internos, como el informe privado de conflictos;
- se producen indicadores de riesgo, no acusaciones.

## Marco legal (para el corpus `legal/`)

| Norma | Qué regula |
|---|---|
| LO 8/2007, de financiación de los partidos políticos (reformada por la LO 3/2015) | Recursos públicos y privados. Prohíbe las donaciones de personas jurídicas a partidos (art. 5) y limita las de personas físicas a 50.000 € al año. Obliga a publicar en la web, en un mes, las donaciones de más de 25.000 € con la identidad del donante, el balance y los créditos pendientes (art. 14.8). Las fundaciones vinculadas sí pueden recibir de personas jurídicas, con límites y notificación al Tribunal de Cuentas (disp. adic. 7.ª). |
| LO 5/1985, LOREG, arts. 121-134 y 175 y siguientes | Gastos y subvenciones electorales. Los proveedores con facturación electoral relevante informan al Tribunal de Cuentas (art. 133). El Tribunal fiscaliza las contabilidades electorales (art. 134). |
| Ley 1/1987, Electoral Valenciana, arts. 39-46 | Subvenciones por escaño y voto en las elecciones a Les Corts, límites de gasto y fiscalización por la Sindicatura de Comptes (art. 45). |
| Ley 7/1985, LRBRL, art. 73.3 | Asignaciones a los grupos políticos municipales: no pueden pagar retribuciones de personal ni bienes patrimoniales, y los grupos deben llevar contabilidad propia. |
| Reglamento de Les Corts (reforma de diciembre de 2025) | Subvenciones a los grupos parlamentarios y su contabilidad específica. |
| Código Penal, arts. 304 bis y 304 ter | Delito de financiación ilegal de partidos. |

## Lo que ya tenemos en el almacén

**BDNS (`subvenciones`).** 1.350 concesiones con beneficiario partido o grupo político, 16,4 M€ de 2022 a 2026:
- **Subvenciones electorales y de funcionamiento de la Generalitat.** Las concede la Subsecretaría de la Conselleria de Justicia e Interior: PP 3,8 M€, PSOE 3,6 M€, Compromís 1,9 M€, Cs 0,6 M€ y Podemos 0,1 M€.
- **Asignaciones a grupos municipales y provinciales** que algunas administraciones registran como subvención: Diputación de Alicante, València, Ontinyent, Torrent, Paiporta, Dénia, Alicante, La Vall d'Uixó… La mayoría de ayuntamientos no las registran en la BDNS.

**Otras tablas útiles:**
- **Resultados electorales** (`ingest/electoral.py`): votos y escaños para comprobar las subvenciones por escaño y voto.
- **BORME:** administradores de empresas, para cruzar con donantes y proveedores de campaña.
- **Contratos** (PLACSP, REGCON, TED): para los cruces con proveedores y donantes.
- **Altos cargos, declaraciones de bienes y retribuciones:** las aportaciones de cargos a su partido no se publican, pero el contexto sirve.
- **REGIA** (grupos de interés).
- **Sindicatura de Comptes** (`sindicom.gva.es`, robots.txt permisivo, ya se usa): informes de fiscalización.

## Dotaciones por periodo

La [consulta del Observatorio](https://bbotella.github.io/observatorio-gasto-valenciano/partidos#grupos-parlamentarios-de-les-corts) separa las previsiones de Les Corts, las asignaciones municipales y los abonos provinciales. Conservamos el periodo del documento para distinguir los semestres y los cambios de mandato. La razón por representante se refiere al importe y a la composición de ese mismo periodo. Un reintegro que recoge un informe puede corresponder a ejercicios anteriores.

Los [cotejos documentales de las bases](../../data/semillas/financiacion_publica_partidos/contrastes_bocv.json) enlazan a las páginas de cada ejercicio. La web muestra el resultado solo al elegir ese año. Se comprueba cada importe por grupo y se mantiene el estado de la descarga automática por separado. Un ejercicio nuevo puede incorporarse sin cotejo manual.

El [BOCV 101 de 8 de noviembre de 2024, pp. 370 y 371](https://www.cortsvalencianes.es/sites/default/files/page/doc/Subvenciones%20GGPP_extracto%20bases%20ejecuci%C3%B3n%202025.pdf#page=1) recoge para 2025 la misma distribución ordinaria que la tabla siguiente. La [asignación extraordinaria](https://www.cortsvalencianes.es/sites/default/files/page/doc/Subvenciones%20GGPP_extracto%20bases%20ejecuci%C3%B3n%202025.pdf#page=2) de 57.648 € al Grupo Socialista se mantiene aparte.

El [extracto de 2026](https://www.cortsvalencianes.es/sites/default/files/page/doc/Subvenciones_GGPP_extracto_bases_ejecuci%C3%B3n_2026.pdf) reproduce las dos páginas con trazos que no se pueden leer como texto. Cuando el extracto está vacío al extraer el texto, el lector busca en el [índice de presupuestos de Les Corts](https://www.cortsvalencianes.es/es/parlament-obert/transparencia/economica/presupuesto/presupuesto) las bases completas del mismo año. La publicación conserva la huella y URL del PDF que aportó las cifras. Si hay más de un candidato, el ejercicio difiere o las cantidades no cuadran, se mantiene el reparto validado.

El 29 de diciembre se comprobaron las doce filas ordinarias del proyecto de 2026 en la disposición adicional segunda del [BOCV 177 de 29 de octubre de 2025, pp. 84 y 85](https://www.cortsvalencianes.es/sites/default/files/page/doc/Bases_ejecuci%C3%B3n_Presupuesto_Corts_2026.pdf#page=13). El apartado primero, punto 1.1, prevé 10.500 € mensuales por grupo y 2.580 € por diputado y mes. El cálculo de doce meses reproduce los importes publicados.

| Grupo | Diputados | Parte fija | Parte variable | Total ordinario |
|---|---:|---:|---:|---:|
| Popular | 40 | 126.000 € | 1.238.400 € | 1.364.400 € |
| Socialista | 31 | 126.000 € | 959.760 € | 1.085.760 € |
| Compromís | 15 | 126.000 € | 464.400 € | 590.400 € |
| Vox | 13 | 126.000 € | 402.480 € | 528.480 € |
| **Total** | **99** | **504.000 €** | **3.065.040 €** | **3.569.040 €** |

El [punto 3 de la misma disposición](https://www.cortsvalencianes.es/sites/default/files/page/doc/Bases_ejecuci%C3%B3n_Presupuesto_Corts_2026.pdf#page=14) reserva aparte al Grupo Socialista una subvención extraordinaria de 57.648 € para asistencia personal, sujeta a justificación. Queda fuera del reparto ordinario. La lectura del boletín indexado permite comprobar los importes, pero carece de la huella del archivo que exige el proceso automático. El panel mantiene por separado el estado de esa descarga.

## Fuentes nuevas

### Prioridad alta

| Fuente | Qué aporta | Acceso | Notas |
|---|---|---|---|
| **Sindicatura de Comptes: fiscalización de las contabilidades electorales de las elecciones a Les Corts** (2019 y 28-5-2023) | Por partido: gastos electorales, subvenciones y anticipos, límites de gasto, incidencias. Puede incluir proveedores principales y deudas con entidades financieras. | `www.sindicom.gva.es`: robots.txt permisivo, ya se usa en `ingest/sindicatura_*.py`. PDF. | Informe exigido por el art. 45 de la Ley 1/1987. Es la fuente autonómica más directa. |
| **Sindicatura: control de las subvenciones a los grupos parlamentarios de Les Corts** (cuentas anuales de Les Corts y control financiero desde 2022) | Importes por grupo (3,9 M€ en 2022), incumplimientos, cuentas presentadas fuera de plazo, gastos sin justificar. | Mismo dominio. PDF. | La Sindicatura y la Agència Antifrau han señalado su opacidad. |
| **Tribunal de Cuentas: informes de fiscalización de los partidos** (estados contables por ejercicio: n.º 1.532 de 2018-2019 y n.º 1.573 de 2020) y **de sus fundaciones y entidades vinculadas** (n.º 1.492 de 2018-2019 y el de 2021-2022, aprobado el 25-9-2025) | Ingresos públicos y privados, donaciones, deudas con entidades financieras, condonaciones e irregularidades. Por partido y, a veces, por sede territorial. En las fundaciones, las aportaciones de personas jurídicas. | `www.tcu.es` no respondió, ni siquiera el robots.txt (igual que en la búsqueda de etiquetas). Hay copias oficiales en el **Congreso** (`www.congreso.es/docu/inf_fiscTC/...`, robots.txt permisivo) y resoluciones de la Comisión Mixta en el BOE. | Las cifras son estatales. Las sedes de la CV aparecen solo cuando hay incidencias, salvo en Compromís, que es un partido valenciano. |
| **Tribunal de Cuentas: elecciones locales de 28-5-2023** (informe n.º 1.612, aprobado el 27-2-2025), **elecciones generales de 2023** y **europeas de 2024** | Contabilidad electoral por formación: gastos, subvenciones, proveedores y entidades financieras que informan por el art. 133 de la LOREG. | Copias en congreso.es y BOE. | Las locales cubren los 542 municipios de la CV. |
| **Webs de transparencia de los partidos** | Cuentas anuales, informes del Tribunal de Cuentas y **donaciones de más de 25.000 € con identidad del donante** (art. 14.8 de la LO 8/2007). | **pp.es** y **compromis.net**: robots.txt permisivo. **voxespana.es**: robots.txt prohíbe a todos los agentes de IA la carpeta de PDF (`/wp-content/themes/voxespana/pdfs/`), así que no se usa. **psoe.es**: protección anti-bots (Incapsula); no se automatiza. **pspv-psoe.org** no respondió. | Los donantes personas físicas son datos personales: solo para cruces internos, nunca en la web. Las personas jurídicas no pueden donar a partidos, pero sí a sus fundaciones. |

### Prioridad media

| Fuente | Qué aporta | Acceso | Notas |
|---|---|---|---|
| **DOGV** | Órdenes de cuantías de subvenciones electorales (p. ej., la Orden 5/2023: 13.923 € por escaño y 0,70 € por voto), resoluciones de anticipos y liquidaciones, y la línea presupuestaria S1643000 «Subvención a partidos políticos para gastos electorales». | `dogv.gva.es`: robots.txt permisivo. Es un dominio distinto de www.gva.es. | Sirve para contrastar la BDNS con las cuantías legales y con los resultados electorales. |
| **Portal de transparencia de Les Corts** | Asignaciones a grupos parlamentarios y, desde 2022, sus cuentas. | `www.cortsvalencianes.es`: robots.txt permisivo, ya se usa. | Según la prensa, a menudo solo publica totales. |
| **Asignaciones a grupos de las diputaciones y de los grandes ayuntamientos** | Bases de ejecución del presupuesto (fijo por grupo y variable por concejal), cuentas de los grupos y reintegros (p. ej., 100.000 € de PP, PSPV y EU en la Diputación de Alicante, 2017-2018). | diputacionalicante.es, dipcas.es y valencia.es: robots.txt permisivo. dival.es no respondió. | El Tribunal de Cuentas (informe n.º 1.554, capitales de provincia, 2022) encontró pagos de grupos municipales a cuentas y NIF de los partidos en 14 a 17 capitales. València publica el histórico de dotaciones a sus grupos. |
| **Registro de Partidos Políticos (Ministerio del Interior)** | Partidos, federaciones y coaliciones activos con su NIF, para identificar beneficiarios y contratistas. | Consulta web en `servicio.mir.es` (no respondió) y un dataset de 2019 en datos.gob.es. | El listado histórico solo se obtuvo por solicitud de acceso (Maldita, 2024). |
| **Registro de Fundaciones** | Fundaciones vinculadas a partidos con sede en la CV. | El de la CV está en gva.es (excluido). El estatal, en el Ministerio de Justicia. Las fundaciones se identifican también por los informes del Tribunal de Cuentas. | Las fundaciones son la vía legal de financiación por personas jurídicas. |
| **infoelectoral.interior.gob.es** | Resultados electorales oficiales. | robots.txt: `ai-train=no`, `use=reference`, y prohíbe `ClaudeBot`. | No se usa para automatizar. Los resultados ya están en `ingest/electoral.py` por otra vía. |

### Prioridad baja o contexto

| Fuente | Qué aporta | Acceso |
|---|---|---|
| **Sentencias firmes** sobre financiación ilegal en la CV: Gürtel (pieza valenciana, campañas del PPCV 2007-2008, Orange Market, AN 2018); Taula; Erial (AN, 2024); Brugal; Imelsa… | Patrones documentados: contratos con empresas que financiaron campañas, facturas falsas, donaciones encubiertas. Sirven para definir indicadores y como etiquetas cualitativas. | CENDOJ prohíbe crear bases de datos sin acuerdo con el CGPJ (`docs/fuentes/etiquetas_externas.md`): solo citas de sentencias concretas a mano. Comunicados del CGPJ en poderjudicial.es. |
| **Comisiones de investigación de Les Corts** | Dictámenes sobre financiación (p. ej., la de Feria Valencia o la de la financiación del PPCV). | cortsvalencianes.es |
| **Agència Antifrau** | Recomendaciones sobre las subvenciones a grupos de Les Corts y posibles casos. | antifraucv.es (robots.txt permisivo salvo `?` y `/wp-admin/`). |
| **Prensa** (Valencia Plaza, eldiario.es, Maldita…) | Pistas de casos y documentos, como la auditoría de la Diputación de Alicante a los grupos o las transferencias de 446.000 € del grupo del PP de la Diputación al partido. | Solo como pista, nunca como dato. |

## Indicadores posibles

1. **Proveedores de campaña que luego contratan con la administración** (el patrón de Orange Market). Proveedores de las contabilidades electorales (Sindicatura y Tribunal de Cuentas) × adjudicatarios en PLACSP y REGCON del gobierno que formó ese partido, antes y después de las elecciones. Solo personas jurídicas.
2. **Donantes de fundaciones vinculadas que son contratistas.** Aportaciones de personas jurídicas a fundaciones (Tribunal de Cuentas) × adjudicatarios. Los donantes personas físicas de más de 25.000 € se cruzan con administradores del BORME **solo en el informe privado**.
3. **Asignaciones a grupos municipales:**
   - pagos con el NIF del partido en vez del NIF propio del grupo (BDNS);
   - importe por concejal frente a ayuntamientos del mismo tramo de población, como en la comparación de pares que ya se hace;
   - administraciones que no registran las asignaciones en la BDNS.
4. **Subvenciones electorales y resultados.** Comparar lo concedido en la BDNS con lo que corresponde por escaños y votos (Orden 5/2023 y `ingest/electoral.py`) y con los anticipos.
5. **Deuda bancaria y condonaciones.** Créditos pendientes y condonaciones por sede (Tribunal de Cuentas). Condonar deuda equivale a una donación prohibida.
6. **Grupos parlamentarios de Les Corts.** Incidencias de la Sindicatura por grupo y ejercicio: cuentas fuera de plazo y gasto sin justificar.
7. **Calendario.** Concentración de adjudicaciones o subvenciones a proveedores o donantes en los meses previos a las elecciones (28-5-2023, 23-7-2023, 9-6-2024), con la línea base de 2019.

## Orden de trabajo propuesto

1. Informes de la Sindicatura (contabilidad electoral de Les Corts 2019 y 2023, y control de los grupos de Les Corts): parser de PDF como en `ingest/sindicatura_contratacion.py`.
2. Clasificar en la BDNS los beneficiarios partido, grupo o fundación (tabla `beneficiarios_politicos`), con los indicadores 3 y 4.
3. Informes del Tribunal de Cuentas desde congreso.es: partidos, fundaciones y elecciones locales y generales de 2023. Tablas de proveedores y entidades financieras, e indicadores 1, 2 y 5.
4. Cuentas y donaciones de pp.es y compromis.net (una descarga por ejercicio), solo para análisis interno cuando haya personas físicas.
5. DOGV: órdenes y resoluciones de subvenciones electorales.
6. Página «Partidos» en el portal, con datos agregados por formación y por administración y sin personas físicas.

## Ideas añadidas a partir de un comentario externo (13-12-2026)

El comentario no aporta casos concretos; muchos estarían prescritos. Sí aporta **dónde mirar**:

**1. Gasto de campaña por encima del límite, pagado en B.** La contabilidad electoral solo recoge lo que el partido declara.
- **Límite frente a lo declarado.** El límite de gasto en elecciones locales depende de la población (LOREG, art. 193). Se puede calcular por formación con las cifras del INE y comparar con lo declarado en el informe n.º 1.612 del Tribunal de Cuentas. Advertencias:
  - el informe da totales por formación, no por municipio;
  - solo están obligadas a presentar cuentas las formaciones que piden subvención o anticipo.
- **Pagos encubiertos con dinero municipal** (patrón Gürtel: la administración paga actos de campaña). Contratos de publicidad, eventos, imprenta, fiestas y pequeñas obras («inauguraciones») en los meses anteriores a cada elección, comparados con los mismos meses de años sin elecciones. Se puede hacer **ya** con PLACSP, porque 2019 y 2023 son años electorales.
- **Proveedores de campaña que son también contratistas** del ayuntamiento en esas fechas.

**2. Ingresos que no cuadran con el gasto.**
- Las cuotas de militantes y las aportaciones de cargos públicos no alcanzan para pagar las sedes y el personal.
- En las cuentas que fiscaliza el Tribunal de Cuentas, por partido y, cuando lo detalla, por sede territorial:
  - estructura de ingresos: cuotas, aportaciones de cargos, subvenciones, donaciones y créditos;
  - déficits continuados, deuda bancaria creciente y **condonaciones**, que son donaciones prohibidas;
  - **venta de inmuebles** para pagar deudas: el Tribunal de Cuentas recoge las enajenaciones, y el BORME y la prensa dan el contexto.
- **Entidades financieras acreedoras de partidos** (informes del Tribunal de Cuentas) que además son contratistas o adjudicatarias de operaciones de crédito de la misma administración.

El caso de las cajas valencianas, con consejos nombrados por los partidos y créditos a esos mismos partidos, queda fuera del periodo de estudio y su sistema ya no existe. Sirve como patrón: **acreedor del partido y a la vez proveedor financiero del gobierno de ese partido**.

**3. Los grupos de interés detrás de la financiación.** Donantes de fundaciones, proveedores de campaña y acreedores, cruzados con el REGIA, el BORME (grupos empresariales y administradores comunes, `analysis/redes.py`) y los adjudicatarios. Es lo que el informe privado de conflictos ya hace para los cargos públicos.

**4. El papel de los técnicos.** Un contrato no se adjudica sin informes técnicos y sin la fiscalización de la Intervención. Sin señalar a personas (no se publican nombres de empleados públicos):
- **Acuerdos contrarios a reparos (ACO) y omisión de la fiscalización previa (OFP).** Ya están en el almacén (`ingest/sindicatura_control.py`). Un ACO es justo el caso en que el político levanta la objeción de la Intervención: dónde se concentran, en qué materias y si coinciden con los contratos con alertas.
- **Peso de los criterios de juicio de valor.** PLACSP publica los criterios de adjudicación con su peso (`cac:AwardingCriteria`, `cbc:WeightNumeric`; aún no se ingieren). Que el informe técnico decida mucho de la puntuación es un indicador clásico de riesgo. Por órgano: proporción de adjudicaciones decididas por la parte subjetiva y repetición del mismo adjudicatario.
- **Composición de las mesas de contratación.** Solo está en los PDF de las actas y son personas físicas. Como mucho, un agregado por órgano, del tipo «siempre la misma mesa»; nunca nombres.
- **Cambios normativos que relajan controles:** decretos de simplificación, subida de umbrales, emergencias. El corpus legal ya registra estos cambios y se pueden fechar frente a los cambios de comportamiento.

**Fuentes descartadas en esta ronda:**
- **Junta Electoral Central:** niega el acceso automático incluso al robots.txt (Access Denied). Sus acuerdos sobre publicidad institucional en periodo electoral (LOREG, art. 50) solo pueden citarse a mano.
