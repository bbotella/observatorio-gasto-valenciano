# Series del portal y reglas de contraste

[Estado y documentos de origen](https://bbotella.github.io/observatorio-gasto-valenciano/estado) · [Prospección inicial](ampliacion.md) · [Catálogo ejecutable](../../analysis/portal/catalogo.py) · [Actualización y controles](../despliegue.md)

El catálogo adicional tiene **63 grupos de descarga**. Un grupo puede incluir muchos documentos o compartir un libro con otro. El panel recoge además diez fuentes principales, la fiscalización de la Sindicatura y cuatro series de dotaciones a grupos políticos. Se añaden nueve grupos de documentos revisados. En total son 87 grupos en el corte del 29 de diciembre de 2026. Los índices de búsqueda se calculan a partir de estos datos y no constituyen una fuente adicional. Los recuentos de esta ficha corresponden a la comprobación de diciembre de 2026. La [cobertura publicada](../../site/src/data/estado.json) es la referencia para cada actualización.

Las páginas del portal enlazan con el organismo que publica cada serie. En el apartado *Documentos* se pueden buscar las descargas por nombre, filtrar por organismo y obtener las URL y huellas SHA-256 en CSV. Las series con formularios se reproducen con los parámetros de los módulos de descarga. En [Descargar las tablas del análisis](https://bbotella.github.io/observatorio-gasto-valenciano/estado#descargar-las-tablas-del-analisis) se indica la cobertura y el número de filas de cada fichero Parquet de las series adicionales e índices.

## Haciendas locales

[Mapa](https://bbotella.github.io/observatorio-gasto-valenciano/mapa) · [Servicios](https://bbotella.github.io/observatorio-gasto-valenciano/servicios) · [Presupuestos](https://bbotella.github.io/observatorio-gasto-valenciano/presupuestos) · [Descargas](../../ingest/municipal.py) · [Cálculos](../../analysis/portal/finanzas.py)

| Grupo | Qué se puede comprobar | Límite |
|---|---|---|
| `saldo` | Cuenta 413 de los ayuntamientos y las diputaciones. Las liquidaciones se distinguen de los cuatro trimestres. | Si la ventana de Hacienda avanza, se conservan los cortes anteriores. El signo negativo sin cifra y el cero se distinguen. |
| `deuda`, `deuda_provincial` | Deuda viva de los 542 ayuntamientos y las tres diputaciones. Los libros expresados en miles se convierten a euros. | Es una posición de fin de año. Sumar los años no mide el gasto. |
| `pmp` | Periodo medio de pago municipal y provincial. | Hay entidades mensuales y trimestrales. Para una comparación amplia se propone el último cierre trimestral disponible. |
| `sueldos_ley` | [Retribuciones de altos cargos en el DOGV](altos_cargos.md#retribuciones-ley-de-presupuestos). Contraste por año y categoría con las tablas de GVA Oberta en [Cargos](https://bbotella.github.io/observatorio-gasto-valenciano/cargos#retribuciones). Se mantienen separadas de las alcaldías. |
| `presidencia` | [Nombramientos y ceses de la Presidencia de la Generalitat](altos_cargos.md#presidencia-en-el-boe). | El corte es la última edición validada del BOE. Los cambios de coalición y de apoyos se revisan por separado. |
| `alcaldias`, `escrutinio` | [Alcaldías y actas](electoral.md) | Partido al constituirse el ayuntamiento. Se comparan las cifras de la Junta Electoral Central, la Generalitat y el padrón sin atribuirles cambios de gobierno posteriores. |
| `ispa` | Retribución bruta de la alcaldía y relación de ayuntamientos que no remitieron información. | En elecciones se suman periodos de ejercicio del cargo. No se publican nombres ni se equipara la falta de respuesta a una remuneración nula. |
| `cesel` | Coste efectivo del ayuntamiento en 43 servicios. [Cinco ratios físicos](../../analysis/portal/servicios.py) cubren alumbrado, residuos, agua, saneamiento y transporte. | La comparación usa el mismo servicio, año, tramo y gestión. Los denominadores son puntos de luz, toneladas, metros de red, viviendas y viajeros. Los entes dependientes quedan fuera. |
| `icv` | Límites municipales, comarcas, riesgo de despoblamiento y beneficiarios de la línea específica. | El riesgo y la financiación se observan por separado. La simplificación del polígono se usa solo para dibujar el mapa. |

La fuente principal [CONPREL](https://serviciostelematicosext.hacienda.gob.es/SGFAL/CONPREL/) publica avances y cierres. En el avance de 30 de noviembre se han leído 525 presupuestos iniciales de 2026 y 491 liquidaciones de 2025. En cada comparación se usa la referencia de población del ejercicio. Si falta, se omite la ratio. El código de [importación](../../ingest/hacienda_eell.py) comprueba la edición antes de sustituir datos.

El 29 de diciembre de 2026 se contrastaron los [15 archivos nacionales](https://bbotella.github.io/observatorio-gasto-valenciano/estado?editorDoc=CONPREL#documentos) de los ejercicios incluidos desde 2019. Coinciden al céntimo 25.915 importes de presupuesto inicial, 23.304 de crédito definitivo y 21.540 de obligaciones reconocidas. El control abarca los capítulos de gasto consolidado de los ayuntamientos. Las cifras de los organismos dependientes sin consolidar, los pagos y los documentos que completan los huecos en otras fuentes quedan fuera del cotejo.

Los dos avances conservan la huella de su primera descarga. En los 13 extractos históricos que carecían de ella se indica la huella del ZIP leído para este contraste. El [verificador](../../pipeline/verificar_conprel.py) compara código INE, capítulo y fase. Un cambio de un céntimo en un municipio invalida el cotejo del ejercicio y fase afectados, aunque otro municipio compense la diferencia. Los [controles de publicación](../../analysis/portal/conprel.py) distinguen el presupuesto de la liquidación.

### Cobertura de los ayuntamientos y sus entes

La [vista de cuentas](https://bbotella.github.io/observatorio-gasto-valenciano/cuentas) responde por separado a cuatro preguntas. Qué presupuesto inicial se aprobó, qué gasto se reconoció, qué pagos constan al cierre y cuándo se presentó la cuenta. Las fuentes complementarias se usan una sola vez por ayuntamiento, ejercicio y fase. Los datos individuales no sustituyen a la serie consolidada en el mapa.

| Comprobación a 29 de diciembre de 2026 | Resultado | Límite |
|---|---|---|
| Presupuesto inicial de 2026 | 525 ayuntamientos en Hacienda y 12 adicionales en boletines provinciales. Cobertura de 537 de 542. | Hay dos boletines donde difieren los capítulos y el total, otro sin cuantías y dos municipios sin un documento validado. La falta de un documento por sí sola no acredita una prórroga. |
| Liquidación de 2025 | 491 en Hacienda, 39 adicionales en la [Sindicatura](https://www.sindicom.gva.es/detall-i-agregats-de-les-entitats-locals), tres en [Rendición de Cuentas](https://www.rendiciondecuentas.es/) y [una en Ibi](https://www.ibi.es/wp-content/uploads/2026/11/10-LIQUIDACION-PRESUPUESTO-GASTOS-CORRIENTE-2025.pdf#page=30). Cobertura de 534 de 542. | Las 43 adicionales corresponden al propio ayuntamiento. Una cuenta general presentada puede aún carecer de importes públicos verificables. |
| Fases con ambas coberturas | 530 municipios tienen las dos fases anteriores. | Los ejercicios son distintos. No se calcula la ejecución del presupuesto nuevo con la liquidación anterior. |
| Contraste por capítulo de 2025 | 477 comparaciones del propio ayuntamiento con Hacienda. En 461 coinciden crédito definitivo, obligaciones y pagos y en 16 difieren algunos capítulos. | Se muestran las dos fuentes y los capítulos afectados. Una cuenta sin desglose económico se conserva como total. |

Los [trámites de cierre](../../data/semillas/cuentas_locales/tramites.json) documentan el progreso de las cuentas sin cubrir huecos con importes supuestos. En diciembre se anunció la exposición de la cuenta general de 2025 de [Benilloba](https://www.dip-alicante.es/bop2/pdftotal/2026/12/02_230/2026_009327.pdf), [Fuente la Reina](https://bop.dipcas.es/PortalBOP/api/descargarAnuncio/es/2eeQL2PzSn) y [Castellnovo](https://bop.dipcas.es/PortalBOP/api/descargarAnuncio/es/MLzYarYTpy). En [l’Alcúdia](https://videoactes.lalcudia.com/wp-content/uploads/2026/09/CONVOCATORIA_PLE_29-09-26.pdf) la convocatoria del pleno del 29 de septiembre cita el decreto de aprobación de la liquidación en el punto 9. Ninguno de estos documentos detalla los gastos por capítulo. No cambian los importes ni el estado de rendición comunicado por la Sindicatura.

La [extracción de los libros publicados](../../ingest/cuentas_locales.py) sigue los índices de la Sindicatura y lee cuatro conjuntos de datos de Tableau. En 2019–2025 hay 4.840 liquidaciones de entidades, con 4.826 que pasan los controles aritméticos y 14 con alguna incidencia, incluidas dos sin importes. Hay además 679 cuentas de sociedades. La [comprobación de contenido](../despliegue.md#verificación-desde-otra-conexión) permite verificar el ZIP cuando solo cambia el empaquetado.

El [inventario de la Sindicatura, INVENS](https://www.sindicom.gva.es/inventari-dens-subjectes-a-rendicio-de-comptes-invens), recoge 9.149 filas de 2017 a 2025. En el último ejercicio consta información de 1.035 entes, con 1.029 NIF cumplimentados. Se conservan 297 NIF de la serie histórica localizados en [INVENTE](https://www.pap.hacienda.gob.es/invente2/pagDocumentosPublicosDescarga.aspx), 293 del último ejercicio. Este contraste usa un inventario estatal con alcance propio. No se extrapola su cobertura al conjunto del sector público local.

La [actividad por entidad](../../analysis/portal/actividad_local.py) distingue las compras por perfil o DIR3 unívoco, las adjudicaciones a la entidad y las ayudas que recibe. Las fuentes que describen el mismo hecho se mantienen separadas. Un pago se muestra solo en la fuente que lo identifica.

### Ediciones revisadas y documentos

- [GVA Oberta](gvaoberta_manual.md) aporta los convenios, las encomiendas, el anexo de consultorios, la publicidad institucional y las series de agenda, viajes y obsequios. El catálogo conserva las fechas de lectura, los enlaces públicos y las huellas.
- [Servicios sociales](https://bbotella.github.io/observatorio-gasto-valenciano/sociales) distingue el contrato programa por bloque y anualidad, la revisión en adendas y otros documentos, la concesión del periodo y el pago registrado en GVA. La revisión de los PDF es independiente de la descarga de concesiones de BDNS.
- Los [64 recursos seleccionados](https://bbotella.github.io/observatorio-gasto-valenciano/contratos#recursos) del [TACRC](https://www.hacienda.gob.es/es-ES/Areas%20Tematicas/Contratacion/TACRC/Paginas/Resoluciones.aspx) remiten a 62 licitaciones distintas. Se contrastan órgano, referencia, objeto y cronología. Las [notas de revisión](../../data/semillas/recursos/tacrc.json) conservan las variantes de numeración y las diferencias de fechas. La selección no permite deducir tasas de recurso por organismo.
- En [Tesorería](https://bbotella.github.io/observatorio-gasto-valenciano/tesoreria?vista=expedientes) el cotejo por expediente exige referencia, órgano y persona jurídica inequívocos. Se excluyen endosos y atribuciones ambiguas. La cobertura de este enlace depende de los campos de los ficheros de origen.

## Transferencias e inversión

[Inversiones](https://bbotella.github.io/observatorio-gasto-valenciano/inversiones) · [Fondo municipal](https://bbotella.github.io/observatorio-gasto-valenciano/fondos) · [Planes provinciales](../../analysis/portal/planes.py) · [Detalle de la conciliación](fondo_cooperacion.md)

| Grupo | Cobertura y reglas |
|---|---|
| `compensaciones` | Resoluciones de Hacienda sobre beneficios fiscales de la DANA. Las columnas acumuladas se leen una sola vez. |
| `dana_estado` | [Ayudas estatales por la DANA](dana_estado.md). Cruce de la BDNS con DIR3 y resoluciones. Se distinguen topes, concesiones, recursos y renuncias. La asignación dudosa de un convenio queda fuera de las cifras municipales. |
| `reconstruccion` | La [Orden TMD/101/2025](https://www.boe.es/eli/es/o/2025/01/31/tmd101) incluye 74 ayuntamientos valencianos. Se trata de la concesión del anexo inicial, con [modificaciones posteriores](https://www.boe.es/buscar/doc.php?id=BOE-A-2026-605). |
| `infodana` | [Inversión territorial del visor estatal](https://infodanarecuperacion.es/visor/). Se contrasta el recuento del servicio con el extracto y se separa la Diputación de Valencia. Puede solaparse con las demás líneas de esta sección. |
| `pla_obert` | [Expedientes de la Diputación de València](https://plaobert.dival.es/). Se distingue el importe declarado del computable tras renuncias y se separan municipios, entidades menores y mancomunidades. |
| `impulsa` | Límites de ayuda de la Diputación de Castellón por bienio y municipio. Una cifra máxima no acredita una adjudicación. |
| `planifica` | Inversión provincial y municipal de Alicante. Las revisiones de anualidades se publican aparte para evitar sumar dos veces la misma obra. |
| `bop_fondo` | [Aportaciones de la Diputación de Valencia](https://bbotella.github.io/observatorio-gasto-valenciano/fondos?vista=provincial) por tramo, entidad y anuncio. Una corrección sustituye al reparto previo. Se distinguen las órdenes de pago, los totales impresos y los importes legibles. |
| `fcm`, `dogv_fcm` | Las [resoluciones y correcciones](../../analysis/portal/resoluciones.py) se agrupan por ejercicio y línea. Una fila compartida entre anexos solo se cuenta una vez. El [seguimiento de diferencias](fondo_cooperacion.md) usa NIF y convocatoria. Se conservan las versiones del contraste y se distinguen las lecturas históricas fuera de la ventana de la BDNS. Las [coincidencias de tesorería](../../analysis/portal/transferencias.py) son pistas y pueden proceder de otra transferencia. |

## Registros locales y contratación

[Explorar registros](https://bbotella.github.io/observatorio-gasto-valenciano/local) · [Buscador](https://bbotella.github.io/observatorio-gasto-valenciano/explorar) · [Lectura de perfiles](../../analysis/portal/perfiles.py) · [València](../../analysis/portal/valencia.py)

| Grupo | Cobertura y reglas |
|---|---|
| `fisabio` | [Convenios de investigación sanitaria](gvaoberta_manual.md#fisabio). Los libros anuales se actualizan desde el índice de la fundación. El contraste con el registro y con los CSV exige inscripción única, entidad y fecha de firma. |
| `vlc_ejecucion_gastos`, `vlc_ejecucion_ingresos` | Acumulados mensuales del Ayuntamiento de València. Se selecciona un corte por ejercicio. Las celdas ilegibles se conservan como ausencias. Para el crédito definitivo se comprueba la identidad entre inicial, modificaciones y definitivo. |
| `vlc_nominativas` | La administración, el ejercicio y el NIF permiten comparar los totales con BDNS. Una misma entidad puede recibir varias ayudas. |
| `vlc_caja_fija`, `vlc_pmp` | Caja fija agrupada y periodo medio de pago. Solo las observaciones globales del mismo periodo se contrastan con Hacienda. |
| `torrent`, `ligate` | [Perfil de Torrent](https://torrent.es/perfil-del-contratante/datos/) y [menores de la Diputación de Alicante](https://abierta.diputacionalicante.es/informacion-economica-presupuestaria-y-estadistica/contratacion/). Se exige canal, referencia y NIF. Si falta el NIF del órgano en PLACSP se admite su DIR3 y nombre exacto cuando solo corresponden a un NIF conocido. Se distinguen las diferencias de hasta cinco céntimos. No se comparan importes con lotes múltiples, varios adjudicatarios o IVA indeterminado. |
| `encargos_alicante`, `caja_dip` | Encargos de la Diputación y totales trimestrales por área. Las referencias reutilizadas entre ejercicios se conservan. Se comprueba el total general de caja fija. |
| `emp`, `cpm` | [Encargos y consultas preliminares](../../analysis/portal/canales.py) en canales propios de PLACSP. Una versión por anuncio. Se separan las bajas y las coincidencias que solo dependen del código postal. |
| `compradores` | [Perfiles del contratante](https://datos.gob.es/es/catalogo/e05250001-perfiles-de-contratante-de-los-organos-de-contratacion-alojados-en-la-plataforma-de-contratacion-del-sector-publico). Se conservan las versiones del catálogo a partir de la primera observación. En los expedientes se exige ID explícito o, si falta, DIR3 y nombre exacto unívocos sin conflicto de NIF. |

El [directorio de perfiles](../../analysis/portal/compradores.py) conserva 2.165 perfiles por dependencia y otros tres identificados únicamente por un NIF de entidad local. La entidad es distinta de cada unidad contratante. En la navegación municipal se admite una Alcaldía o un Pleno sin coincidencia de NIF si el DIR3 y la denominación completa del ayuntamiento concuerdan. Ambos identificadores permanecen visibles. Esta regla no reasigna contratos ni importes.

## Tesorería, ayudas y entidades

[Movimientos](https://bbotella.github.io/observatorio-gasto-valenciano/tesoreria) · [Investigaciones](https://bbotella.github.io/observatorio-gasto-valenciano/investigaciones) · [Metodología](https://bbotella.github.io/observatorio-gasto-valenciano/metodologia)

| Grupo | Cobertura y reglas |
|---|---|
| `movimientos`, `caja` | [Movimientos presupuestarios de gasto](https://dadesobertes.gva.es/es/dataset/5d3f7d94-2d72-41f0-8410-7c84ddf3e4bc) y caja fija de la Generalitat. Se eliminan los extractos móviles duplicados. Se conservan los ajustes negativos. [Las cuotas y la concentración](../../analysis/portal/tesoreria.py) distinguen el volumen total del importe vinculado a personas jurídicas. |
| `plazos_gva` | Pago medio a proveedores y ayudas. Se separan el grupo consolidado y la Administración. |
| `planes_ayudas`, `ayudasestado`, `minimis` | [Planificación y regímenes de la BDNS](../../analysis/portal/regimenes.py). Se comparan código de concesión, convocatoria, NIF y fecha. No se suma la ayuda equivalente al importe nominal. |
| `campanas`, `campanas_alc` | [Reparto de publicidad institucional](../../analysis/portal/campanas.py) de la Diputación y el [Ayuntamiento de Alicante](https://www.alicante.es/es/contenidos/coste-campanas-publicidad-y-promocion). Se distingue agencia de soporte. Un importe mensual combinado se registra una sola vez. Los meses sin cifra se distinguen de los que declaran cero. |
| `centros_salud`, `sanidad_feder`, `incliva` | Centros por departamento, [operaciones FEDER de Sanidad](https://www.san.gva.es/es/web/fons-feder/gestion-y-seguimiento) y proyectos de investigación. Las referencias repetidas no permiten atribuir a cada grupo el presupuesto del proyecto. |
| `compras_sanidad` | Estados de la compra centralizada sanitaria. Se conservan observaciones anteriores y se coteja el identificador de licitación con PLACSP. |
| `docentes`, `deporte` | Centros docentes y entidades deportivas por identificador jurídico. La fecha del alta deportiva no equivale a la de constitución mercantil. El pago al titular de un centro puede financiar otras actividades. |
| `cooperativas`, `laborales`, `asociaciones` | [Directorios autonómicos](../../analysis/portal/registros.py). Solo se enlazan nombres de asociaciones normalizados de forma unívoca. Las coincidencias nominales se distinguen de los cruces por NIF. |
| `cooperacion` | Proyectos de cooperación y acción humanitaria por año, país y sector. Se publican recuentos, sin imputar importes individuales. |

Los [índices por entidad](../../analysis/portal/operaciones.py) reúnen importes de personas jurídicas por NIF y registro. El [reparto de PLACSP](../../analysis/reparto.py) y el [reparto de REGCON](gva_oberta.md#contratos-lotes-y-adjudicatarios) exigen que la cuantía pueda individualizarse. Las tablas `regcon_repartos` y `regcon_participantes` distinguen la inscripción de la contribución de cada NIF. El mismo gasto puede aparecer en varios registros. En los movimientos sin identificador fiscal se exige una única razón social normalizada y se excluyen endosos. Los códigos de factura se usan solo en el cálculo interno de repeticiones.

## Dotaciones a grupos políticos

[Dotaciones e informes de fiscalización](https://bbotella.github.io/observatorio-gasto-valenciano/partidos#grupos-parlamentarios-de-les-corts) · [Lector anual](../../ingest/dotaciones.py) · [Pruebas de cambio de año](../../tests/test_dotaciones.py)

La revisión mensual busca los ejercicios en los índices de cada institución. Las fechas de comprobación se refieren a los documentos que se han podido descargar y contrastar. Una ficha de procedencia incluye el último ejercicio y su magnitud, el enlace al índice y el documento de reparto.

| Institución | Qué se muestra | Comprobación de diciembre |
|---|---|---|
| [Les Corts](https://www.cortsvalencianes.es/es/parlament-obert/transparencia/economica/presupuesto/subvenciones) | Dotación prevista en las bases de ejecución | Las cuatro dotaciones ordinarias suman 3.569.040 € en el proyecto de 2026. El [BOCV 177, pp. 84–85](https://www.cortsvalencianes.es/sites/default/files/page/doc/Bases_ejecuci%C3%B3n_Presupuesto_Corts_2026.pdf#page=13) permite cotejar los importes. La [lectura de las bases completas](financiacion_partidos.md#dotaciones-por-periodo) reproduce las doce filas cuando el extracto no tiene texto seleccionable. |
| [Ayuntamiento de Alicante](https://www.alicante.es/es/documentos/subvencion-grupos-politicos-municipales-ano-2026) | Asignación por grupo y por concejal | 58.500 € en 2026. Coincidieron 15 filas, incluidos los componentes. |
| [Ayuntamiento de València](https://www.valencia.es/es/cas/dotacion-economica-grupos-pol%C3%ADticos) | Asignaciones del [informe de Intervención](https://www.valencia.es/documents/d/guest/informe_interventor_general) | 179.987,96 € en 2024. Coincidieron ocho filas de asignaciones y justificaciones. |
| [Diputación de Alicante](https://abierta.diputacionalicante.es/informacion-institucional-y-organizativa/grupos-politicos/) | Abono por grupo y periodo | 162.102,59 € en 2023. Coincidieron las 40 filas de los dos mandatos. El abono descuenta reintegros de las solicitudes. |

El histórico inicial se mantiene en [tablas de financiación pública](../../data/semillas/financiacion_publica_partidos). Se añaden los ejercicios nuevos tras validar la institución, el año y el reparto. Si se detectan versiones contradictorias de la misma asignación, un periodo incompleto, una publicación ilegible o un servidor inaccesible, se conserva la versión previa con el aviso correspondiente. La [justificación de gastos de Alicante de 2019 a 2021](https://www.alicante.es/es/documentos/justificacion-subvencion-grupos-politicos-municipales-anos-2019-2020-y-2021-1er-trim) describe usos del dinero. Se mantiene separada de las asignaciones.

## Fondos europeos

[Operaciones y participaciones](https://bbotella.github.io/observatorio-gasto-valenciano/europa) · [Importación](../../ingest/europa.py) · [Criterios de enlace](../../analysis/portal/europa.py)

| Grupo | Cobertura y reglas |
|---|---|
| `cohesion` | FEDER y FSE de la Comunitat Valenciana en 2014–2020. Se contrastan con [Kohesio](https://cohesiondata.ec.europa.eu/d/557j-pmg8) solo los pares unívocos de programa, título, intervención y fechas. |
| `perceptores_mrr` | [Cien principales perceptores finales del Plan de Recuperación](perceptores_mrr.md). Clasificación nacional acumulada por edición. Se verifica el desglose por componente o medida con el PDF o con la hoja de clasificación. |
| `feder_operaciones` | [Lista de operaciones seleccionadas](programas_ue.md) de Hacienda. Contraste con la Comisión Europea por prioridad y objetivo en el mismo mes. El corte territorial distingue los proyectos que abarcan varias regiones. |
| `programas_ue` | [Ejecución de FEDER y FSE+ 2021–2027](programas_ue.md). Presupuesto, operaciones seleccionadas y gasto declarado por comunicación. Se comprueba el desglose provincial cuando consta la misma revisión. |
| `fse_mas` | [Operaciones seleccionadas del FSE+](https://www.mites.gob.es/UAFSE/es/FSE21_27/listado_operaciones/index.htm). El coste total de la operación no equivale a los pagos realizados. |
| `ue_territorio` | [Localizaciones del ICV](https://dadesobertes.gva.es/es/dataset/38fa97fa-512c-4222-a698-adc93431d190). Una actuación puede incluir varios puntos. Si el término de la ficha y las coordenadas discrepan se muestra el contraste. |
| `cordis` | [Horizonte 2020 y Horizonte Europa](https://cordis.europa.eu/projects). Se seleccionan participaciones con NUTS ES52. El importe procede de la contribución europea neta del socio, sin multiplicar el presupuesto del consorcio. |

## Controles y límites

Los [controles de publicación](../../analysis/portal/control.py) comprueban las claves, los años, los recuentos y la presencia de posibles identificadores personales. Las filas con destinatarios físicos pueden intervenir en totales agregados. Las fichas de receptores se limitan a personas jurídicas. La [validación con contratos fiscalizados](sindicatura_contratacion.md) exige una correspondencia única entre expediente, órgano y ejercicio.

El [panel de contraste](https://bbotella.github.io/observatorio-gasto-valenciano/contraste) permite revisar la muestra, los costes relativos, las altas recientes, la concentración por órgano y el cambio de gobierno. El peso de un órgano se calcula sobre los registros observados. No representa la proporción de facturación de la entidad en toda la economía. Las comparaciones identifican diferencias para revisar y no permiten atribuir responsabilidades.

Las series que se publican con nuevos ejercicios se detectan en índices, formularios o catálogos. Los hitos históricos, los periodos de programación y los informes auditados conservan sus fechas. Si cambia un formato, el panel muestra el último corte válido y una advertencia. Véase la [guía operativa](../despliegue.md).
