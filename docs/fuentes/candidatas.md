# Fuentes candidatas (nuevas) — evaluación

La revisión del 29 de diciembre de 2026 incorpora las [fuentes de GVA Oberta](gvaoberta_manual.md), los [inventarios INVENS e INVENTE, cuentas locales y recursos del TACRC](series_portal.md) y el [listado de operaciones FEDER](programas_ue.md). La clasificación de prioridades que sigue es histórica.

Actualización del 27 de diciembre de 2026 en [Ampliación de fuentes](ampliacion.md),
con nuevas líneas de investigación, muestras y cruces municipales. Se conserva debajo
la evaluación inicial y su numeración.

Reconocimiento hecho el **2026-12-10**. Comprobé cada URL desde el entorno de trabajo con `curl` o WebFetch. Las muestras pequeñas están en `data/raw/candidatas/`.

Fuera del alcance de este documento (ya integradas o en curso por otros agentes): PLACSP, BDNS (concesiones y convocatorias), BORME, CONPREL, dadesobertes.gva.es (NEFIS, pagos, caja fija, PMP), BOE consolidado, INE, DIR3, presupuesto GVA 2019–2023, DOGV (decretos-ley) y GVA Oberta (convenios, encargos, registro de contratos, altos cargos). Solo las cito cuando una fuente nueva las complementa.

**Estado de verificación**

- **[V]** Verificada: la URL responde 200 y he inspeccionado el contenido o una muestra.
- **[P]** Parcial: el portal responde, pero no he podido ver el detalle (aplicación JS o formulario POST) o falta confirmar el formato.
- **[NV]** No verificada hoy: el host no era accesible desde el entorno. Los motivos fueron `hacienda.gob.es` redirigiendo a `portalmantenimiento.hacienda.gob.es`, WAF con 403, timeout o certificado no válido. Para estas fuentes indico la URL conocida o la que aparece en buscadores, y hay que **revalidarlas antes de integrar**.

---

## 1. Tabla resumen (ordenada por prioridad)

| # | Fuente | Organismo | Formato | Ids de cruce | Indicador principal que habilita | Esfuerzo | Prioridad | Estado |
|---|---|---|---|---|---|---|---|---|
| 1 | Informe de control interno de EELL (Annex I por entidad: ACO/OFP/AI) | Sindicatura de Comptes | PDF (tabla extraíble) | Nombre de la entidad + provincia (→ INE/DIR3) | Reparos de intervención por ayuntamiento: acuerdos contrarios a reparos, omisión de fiscalización previa y anomalías de ingresos, por año | Medio | **Alta** | [V] |
| 2 | Partido gobernante al inicio de cada legislatura (1979–2023) | ICV / Argos (GVA) | WFS (GML, GPKG) | `cod_ine` | Partido que gobierna cada municipio, para cruzar gasto, contratos y subvenciones con el color político y con el cambio de gobierno (2019 y 2023) | Bajo | **Alta** | [V] |
| 3 | Resultados de elecciones locales 2019 y 2023 por mesa | GVA (dadesobertes) | CSV / ODS | Código de municipio (INE) | Mayorías absolutas o ajustadas y concentración de poder, como contexto de riesgo | Bajo | **Alta** | [V] |
| 4 | TED — API de búsqueda v3 | Oficina de Publicaciones UE | API JSON (POST) + XML eForms | NUTS, nombre del comprador (NIF en eForms) | Contratos SARA no publicados en TED o con datos discordantes respecto a PLACSP; adjudicatarios de contratos armonizados | Medio | **Alta** | [V] |
| 5 | Registro de Grupos de Interés de la CV (REGIA): grupos y actividades de influencia | GVA (dadesobertes) | CSV | NIF del grupo, órgano o cargo | Reuniones de lobbies con altos cargos seguidas de contratos o subvenciones al mismo NIF (o a sus clientes) | Bajo | **Alta** | [V] |
| 6 | Ayudas y subvenciones concedidas por la GVA (2019–2026) y ayudas DANA | GVA (dadesobertes) | CSV / JSON / XML | NIF del beneficiario, código de convocatoria (BDNS), concedente | Importe pagado y reintegros (no están en BDNS); subvenciones a entidades recién creadas; concentración por beneficiario | Bajo | **Alta** | [V] |
| 7 | Registros de Fundaciones, Asociaciones y Cooperativas de la CV | GVA (dadesobertes) | CSV / JSON / XML | CIF/NIF (fundaciones y cooperativas; asociaciones sin NIF), municipio INE | Beneficiario constituido poco antes de la concesión; entidades extinguidas que cobran; domicilios compartidos | Bajo | **Alta** | [V] |
| 8 | Prohibiciones de contratar (ROLECE / JCCPE) | Ministerio de Hacienda | HTML / certificado | NIF | Contratos adjudicados a empresas con prohibición de contratar vigente | Medio | **Alta** | [NV] |
| 9 | Sanciones e inhabilitaciones de subvenciones (endpoint `sanciones` de la BDNS) | IGAE / BDNS | API JSON | NIF + razón social, convocatoria | Subvenciones o contratos a beneficiarios inhabilitados durante el periodo de inhabilitación | Bajo (la API ya está integrada) | ~~Alta~~ **Descartada** | [V] (dic. 2026: solo 4 registros en toda España, todos de Murcia; la BDNS publica solo las sanciones vigentes y casi ninguna administración las comunica) |
| 10 | Resoluciones del TACRC (serie "VAL", por convenio con la GVA) | TACRC (Hacienda) | PDF | Nº de recurso, órgano de contratación, expediente | Recursos estimados por órgano de contratación (pliegos restrictivos, adjudicaciones anuladas) | Alto | **Alta** | [NV] (portal en mantenimiento; los PDF salen indexados) |
| 11 | Resoluciones finales de investigación de la AVAF | Agència Valenciana Antifrau | HTML + documentos (sede) | Nombre de la entidad en el título | Entidades con investigaciones concluidas, conflictos de interés y recomendaciones | Medio | Media-alta | [V] |
| 12 | Informes de fiscalización (contratación EELL, DANA, ayuntamientos concretos, Cuenta General) | Sindicatura de Comptes | PDF | Nombre de la entidad, expediente | Incidencias de fiscalización por entidad, contratos de emergencia DANA y fraccionamiento | Alto | Media-alta | [V] |
| 13 | Rendición de cuentas EELL: cumplimiento (cuentas, contratos, convenios, control interno) | Tribunal de Cuentas + OCEX | HTML (formulario) | Nombre de la entidad, provincia | Entidades que no rinden la Cuenta General o no remiten contratos, convenios o control interno (opacidad) | Medio (scraping) | Media | [P] |
| 14 | PMP de EELL (mensual o trimestral) y morosidad | Hacienda (SGFAL) | XLSX / HTML | Código de entidad (BDGEL), nombre | PMP persistentemente alto (facturas en cajón, reconocimientos extrajudiciales) | Medio | Media | [NV] |
| 15 | Deuda viva de EELL a 31/12 | Hacienda (SGFAL) | PDF / XLSX | Código de entidad, INE | Endeudamiento anómalo y entidades en tutela financiera | Bajo-medio | Media | [NV] |
| 16 | Informes de control financiero permanente y planes de auditoría de la IGGV | Intervenció General GVA | PDF | Nombre de la entidad (sector público instrumental) | Incidencias de control en entes instrumentales (contratación, personal, encargos) | Alto | Media | [V] (listado), [P] (documentos) |
| 17 | Expedientes sancionadores de la CNMC (cárteles en licitaciones) | CNMC | HTML / PDF | Razón social (NIF en la resolución) | Adjudicatarios sancionados por colusión y prohibiciones de contratar derivadas | Medio | Media | [V] (buscador) |
| 18 | BOE: API de sumario diario (II-A nombramientos, V-A contratación, V-B anuncios) | AEBOE | API JSON/XML | Id BOE, departamento | Nombramientos y ceses; anuncios de formalización complementarios a PLACSP | Bajo | Media | [V] |
| 19 | Fondos UE en gestión directa: Financial Transparency System | Comisión Europea | XLSX / CSV anual | Nombre, ciudad, NUTS (sin NIF sistemático) | Perceptores valencianos de fondos UE directos que también reciben fondos públicos locales | Medio | Media-baja | [V] |
| 20 | Kohesio (proyectos FEDER/FSE) + proyectos FEDER-FSE 2014–2020 georreferenciados (ICV) | CE / ICV | Web, API no documentada / WFS | Nombre del beneficiario, NUTS | Doble financiación; concentración de operaciones FEDER por beneficiario | Medio | Media-baja | [P] |
| 21 | Fondos MRR (PRTR): 100 mayores perceptores, informes GVA MRR | Hacienda (PRTR) / Presidencia GVA | PDF | Nombre / NIF (PDF) | Concentración de MRR. **No hay listado completo de perceptores abierto** | Medio | Media-baja | [V] |
| 22 | Beneficiarios PAC (FEAGA/FEADER) | FEGA | ZIP por ejercicio (solo los 2 últimos) | Nombre y municipio (sin NIF; código si ≤1.250 €) | Cargos o empresas vinculadas que también cobran PAC (uso marginal) | Medio | Baja | [V] |
| 23 | CENDOJ (jurisprudencia) | CGPJ | HTML / PDF (buscador) | Nº ROJ, órgano | Contexto: sentencias por prevaricación o malversación que afectan a entidades de la CV | Alto (manual) | Media-baja | [NV] (403/500 intermitentes) |
| 24 | Repositorio de datos sobre procesos por corrupción | CGPJ | Ficheros reutilizables (formato no confirmado) | Territorio (TSJ) | Contexto agregado por territorio; no identifica entidades | Bajo | Baja | [P] |
| 25 | BOP de Alicante, Castellón y Valencia | Diputaciones | HTML / PDF (sin API ni RSS documentados) | CSV del anuncio, nº de anuncio | Modificaciones presupuestarias, subvenciones nominativas, convenios y nombramientos locales | Alto | Media-baja | [V] (portales) |
| 26 | Datos abiertos municipales: València (CKAN), Alicante (ODS trimestrales de menores) | Ayuntamientos | CSV / ODS / API CKAN | NIF (según dataset) | Contratos menores municipales fuera de PLACSP; subvenciones nominativas; declaraciones de bienes | Medio (heterogéneo) | Media-baja | [V] |
| 27 | Tribunal de Cuentas: fiscalizaciones y enjuiciamiento contable | TCu | PDF / HTML | Nombre de la entidad | Alcances contables (responsabilidad contable) en entidades de la CV | Alto | Media-baja | [V] (vía WebFetch) |
| 28 | INVENS — inventario de entes sujetos a rendición | Sindicatura de Comptes | XLSX / PDF | Nombre del ente, nivel (local/autonómico) | Universo completo del sector público instrumental y local (fundaciones, consorcios, sociedades) | Bajo | Media | [P] (el enlace XLSX devuelve HTML) |
| 29 | Registro de Entidades Locales / Consulta de alcaldes y concejales | MPTMD (SEAP) | HTML | Código INE / REL | Composición nominal de corporaciones (nombres de electos para cruzar con BORME) | Medio | Media | [NV] (403 y "en mantenimiento") |
| 30 | Infoelectoral — área de descargas | Ministerio del Interior | ZIP (.DAT) | INE | Candidatos y electos por municipio (alternativa a la nº 3) | Medio | Media-baja | [NV] (WAF 403) |
| 31 | Junta Superior de Contratación Administrativa GVA y Registro de Contratistas CV | Conselleria de Hacienda | PDF / HTML | NIF | Informes y memoria; clasificación de empresas CV | Medio | Baja | [NV] (URLs 404, solo referencias) |
| 32 | EDES — lista pública de exclusiones de la UE | Comisión Europea | HTML | Nombre | Adjudicatarios excluidos por la UE (muy pocos casos españoles) | Bajo | Baja | [P] |
| 33 | Registro de intereses de diputados autonómicos y declaraciones locales | Corts Valencianes / ayuntamientos | PDF / HTML | Nombre | Conflictos de interés (participaciones societarias) | Alto | Baja (fuente dispersa) | [P] |

---

## 2. Fichas

### 2.1 Control externo e interno

#### F1. Sindicatura de Comptes — Informe de fiscalización del control interno en las EELL [V] — Prioridad ALTA
- **Organismo:** Sindicatura de Comptes de la Comunitat Valenciana (OCEX).
- **URL:** listado de informes en https://www.sindicom.gva.es/va/informes (paginado, `?page=N`). Último informe de control interno, ejercicio 2024 (publicado 2026-02): https://www.sindicom.gva.es/public/Attachment/2026/2/informe_fiscalitzacio_exercici_control_intern_eell_2024_val_signat.pdf
- **Datos:**
  - **Annex I:** relación de todas las entidades que rindieron información de control interno: tipo, denominación, provincia, fecha de registro, si fue en plazo, y tres indicadores Sí/No:
    - **ACO**: acuerdos contrarios a objeciones (reparos) de la Intervención;
    - **OFP**: expedientes con omisión de fiscalización previa;
    - **AI**: anomalías en la gestión de ingresos.
  - **Annex II:** entidades que no rindieron.
  - El cuerpo del informe da agregados. En 2024 hubo 224 entidades con 7.738 ACO por 303 M€, y la contratación fue la modalidad de gasto más objetada. También analiza en detalle una muestra de 12 ayuntamientos de más de 30.000 habitantes y la Diputación de Alicante.
- **Formato:** PDF firmado. La tabla del anexo se extrae bien con `pdftotext -layout`, con unas 666 filas de ayuntamientos. Muestra en `data/raw/candidatas/sindicatura_control_intern_2024_annexI_extracto.txt`.
- **Cobertura:** todas las EELL de la CV. Hay un informe anual por ejercicio (hay que localizar los de 2019 a 2023 en el listado). Ojo: el informe usa la terminología valenciana (objecció = reparo).
- **Licencia:** documento público de un órgano estatutario. La web no muestra licencia explícita de reutilización. Citar la fuente.
- **Cruce:** nombre de la entidad + provincia → INE/DIR3 mediante normalización de nombres (ya existe el DIR3).
- **Indicadores:**
  - "Ayuntamiento con acuerdos contrarios a reparos (ACO) en el ejercicio N" y "con omisión de fiscalización previa (OFP)", como serie por año.
  - "No rinde información de control interno" (Annex II).
  - Cruce con contratos menores en PLACSP: entidades con OFP y con un volumen alto de menores al mismo proveedor.
- **Norma:**
  - art. 218 TRLRHL (RDLeg 2/2004): remisión al Tribunal de Cuentas de las resoluciones contrarias a reparos;
  - RD 424/2017 (régimen de control interno del sector público local), arts. 15 y 28;
  - Instrucción de la Sindicatura que regula la remisión de información de control interno (https://www.sindicom.gva.es/instruccio-que-regula-la-remissio-dinformacio-relativa-a-lexercici-del-control-intern-de-les-entitats-locals).
- **Esfuerzo:** medio (un parser por año para la tabla del PDF). **Por qué alta:** es la única fuente pública con un indicador de reparos de intervención por ayuntamiento, y es la señal de riesgo más directa del ciclo del gasto local.

#### F12. Sindicatura de Comptes — resto de informes de fiscalización [V] — Prioridad MEDIA-ALTA
- **URL:** https://www.sindicom.gva.es/va/informes. Ejemplos verificados (HTTP 200, PDF):
  - Contratación de EELL 2023–2024: https://www.sindicom.gva.es/public/Attachment/2026/5/informe_fiscalitzacio_contractacio_entitats_locals_2023_2024_signat.pdf
  - Informe especial de contratación DANA 2024–2025 (sector autonómico): https://www.sindicom.gva.es/public/Attachment/2026/7/informe_especial_fiscalitzacio_contractacio_dana_2024_2025_sector_autonomic_valencia_val_signat.pdf
  - Informe especial de subvenciones DANA (sector autonómico): `/public/Attachment/2026/9/informe_especial_subvencions_dana_sector_autonomic_2024_2025_val_signat.pdf`
  - Informes sobre ayuntamientos concretos (Oriola, Castelló, Bétera, Sant Antoni de Benaixeve, Gandia…), Cuenta General de las EELL 2024, auditorías de cumplimiento de la legalidad en contratación de la Generalitat y de LABORA (DANA), y los volúmenes de la Cuenta General de la GVA (organismos, sociedades, fundaciones, consorcios).
- **Otros recursos en la web:**
  - "Entitats locals que no han remés el Compte General" (enlace a un listado);
  - BADESPAV, la base de datos económica del sector público autonómico (https://www.sindicom.gva.es/va/badespav, con fichas por ente);
  - "Detall i agregats de les entitats locals" (Tableau Public embebido; descarga no confirmada).
- **Formato:** PDF sin datos estructurados de incidencias. Las conclusiones se pueden etiquetar a mano o con LLM, con cita literal y página.
- **Indicadores:** "entidad con salvedades o incumplimientos de legalidad en contratación según el OCEX"; "contrato de emergencia DANA señalado por la Sindicatura"; fraccionamiento de contratos detectado por el auditor. Se usa como etiqueta de verdad para validar los indicadores automáticos.
- **Norma:** Ley 6/1985 de Sindicatura de Comptes; art. 120 LCSP (tramitación de emergencia).
- **Esfuerzo:** alto (texto no estructurado). **Prioridad media-alta:** gran valor probatorio y trazable.

#### F28. INVENS — Inventari d'ens subjectes a rendició de comptes [P] — Prioridad MEDIA
- **URL:** https://www.sindicom.gva.es/inventari-dens-subjectes-a-rendicio-de-comptes-invens (actualizado a 30/11/2026, próxima actualización 29/01/2027; formatos declarados XLSX y PDF).
- **Problema:** el enlace al XLSX (`/public/Attachment/2023/5/INVENS-VALENCI.xlsx`) devolvió HTML y no la hoja. Hay que localizar el enlace vigente desde el visor ("anàlisi visual de l'invens").
- **Utilidad:** universo de entes (local, autonómico y multinivel), incluidos consorcios, fundaciones y sociedades municipales. Sirve para no perder el sector público instrumental local en PLACSP ni en BDNS, y complementa DIR3.
- **Indicador:** medios propios o sociedades municipales que contratan sin aparecer como poder adjudicador.

#### F13. Plataforma de Rendición de Cuentas de las EELL (Tribunal de Cuentas + OCEX) [P] — Prioridad MEDIA
- **URL:** https://www.rendiciondecuentas.es/es/consultadeentidadesycuentas/index.html. Consultas disponibles:
  - `/contratos/`, `/convenios/`, `/control/`, `/buscarCuentas/`, `/buscarEntidades/`;
  - observatorio en `/es/observatorioderendicion/`.
- **Datos (verificado):** las consultas de contratos, convenios y control interno informan **solo del cumplimiento de la obligación de remisión**. El texto literal de la consulta de control interno es "Se informa sobre el cumplimiento de la remisión de la información, sin disponibilidad de acceso a la misma". No publica las relaciones de contratos ni los reparos.
- **La consulta de cuentas** da acceso a las cuentas rendidas: balance, resultado y liquidación. En parte solapa con CONPREL.
- **Formato:** formulario HTML (CCAA + provincia + tipo de entidad). No hay descarga masiva.
- **Indicadores:**
  - "Entidad que no rinde la Cuenta General en plazo";
  - "Entidad que no remite la relación anual de contratos" (art. 335 LCSP);
  - "Entidad que no remite información de control interno" (art. 218 TRLRHL).
- **Esfuerzo:** medio (scraping de formularios para unas 600 entidades). Prioridad media: es una señal de opacidad complementaria a F1.

#### F27. Tribunal de Cuentas — fiscalizaciones y enjuiciamiento contable [V] — Prioridad MEDIA-BAJA
- **URL:** https://www.tcu.es/. Desde `curl` daba timeout y lo verifiqué con WebFetch. Secciones:
  - resultados de fiscalizaciones: `/es/fiscalizacion/actividad-fiscalizadora/resultados-de-las-fiscalizaciones/`;
  - autos y sentencias de responsabilidad contable: `/es/enjuiciamiento/actividad-enjuiciadora/autos-y-sentencias/`.
- **Formato:** PDF y HTML, sin datos abiertos estructurados identificados.
- **Indicadores:** "entidad de la CV con procedimiento de reintegro por alcance"; informes anuales sobre acuerdos contrarios a reparos de EELL de ámbito estatal (para la CV, F1 es más detallado).
- **Norma:** LO 2/1982 y Ley 7/1988 (funcionamiento del TCu).

#### F16. Intervención General de la Generalitat (IGGV) [V/P] — Prioridad MEDIA
- **URL:** https://hisenda.gva.es/es/web/intervencion-general/control-financiero-y-auditorias. Subsecciones verificadas:
  - "Auditorías" (planes anuales 2015–2027): https://hisenda.gva.es/es/web/intervencion-general/auditorias
  - "Control Financiero Permanente" (informes 2015–2026): https://hisenda.gva.es/es/web/intervencion-general/control-financiero-permanente
  - "Control Financiero Específicos", "Auditorías de Fondos Comunitarios", "Información a remitir a Les Corts", "Periodo medio de pago".
- **Formato:** biblioteca documental Liferay (carpetas por año). Los documentos se cargan por JS y no he abierto ningún PDF concreto.
- **Indicadores:** incidencias de control financiero en entes del sector público instrumental (contratación, personal, encargos a medios propios), para cruzar con los encargos de GVA Oberta.
- **Norma:** Ley 1/2015 de Hacienda Pública de la GVA, título VI (control interno).
- **Esfuerzo:** alto (PDF). Prioridad media.

#### F11. Agència Valenciana Antifrau (AVAF) [V] — Prioridad MEDIA-ALTA
- **URLs:**
  - Resoluciones finales de investigación: https://www.antifraucv.es/transparencia/?pk=18143554&stack=18108115. Hay 391 documentos entre 2018 y 2026, con carpetas por año (2024: `?pk=18143579&stack=18108115%2C18143554`).
  - Memorias 2017–2025 (PDF): https://www.antifraucv.es/memorias_avaf/ (p. ej. https://www.antifraucv.es/wp-content/uploads/2026/03/Memoria_Avaf_2025_es.pdf).
  - Buzón de denuncias: https://www.antifraucv.es/buzon-de-denuncias-2/ (no es fuente de datos).
  - Potestad sancionadora: https://www.antifraucv.es/potestad-sancionadora/
- **Datos:** fichas de investigación finalizada y resoluciones de conclusión. El título suele nombrar la entidad, por ejemplo "Resolución de conclusión de actuaciones. Ayuntamiento de Jávea", o la materia: "Régimen retributivo de los miembros de la corporación local", "Presunta causa de abstención de concejal". Los documentos se sirven desde `sede.antifraucv.es/segex/documentoexpediente.aspx?id=…`. No he confirmado si están anonimizados.
- **Formato:** listados HTML + documentos (probablemente PDF).
- **Indicadores:** "entidad con investigación AVAF concluida con recomendaciones o con indicios trasladados a Fiscalía"; tipología (conflicto de interés, selección de personal, contratación).
- **Norma:** Ley 11/2016 de la Agència de Prevenció i Lluita contra el Frau i la Corrupció de la CV.
- **Esfuerzo:** medio (scraping de títulos y fechas; el contenido requiere lectura). Prioridad media-alta como capa de contexto y validación.

#### IGAE (nacional)
- https://www.igae.pap.hacienda.gob.es/ responde 200. Para la CV, su aportación útil ya llega por la BDNS (F9). No le asigno ficha propia.

### 2.2 Contratación

#### F4. TED — Tenders Electronic Daily, API v3 [V] — Prioridad ALTA
- **Organismo:** Oficina de Publicaciones de la UE.
- **URL:**
  - API: `POST https://api.ted.europa.eu/v3/notices/search`, sin clave para búsqueda. Documentación: https://docs.ted.europa.eu/api/latest/index.html
- **Prueba realizada:**
  - Consulta: `{"query":"buyer-country=ESP AND place-of-performance IN (ES52 ES521 ES522 ES523) AND publication-date>=20240101","fields":[...],"limit":3}`.
  - Resultado: **18.527 anuncios** con lugar de ejecución en la CV desde 2024. Muestra en `data/raw/candidatas/ted_search_sample.json`.
  - Campos devueltos: `publication-number`, `notice-type` (cn-standard, pin-only, can…), `buyer-name`, `publication-date` y enlaces a XML eForms y PDF. Con `fields` se pueden pedir `winner-name`, `organisation-identifier-buyer`, importes, etc.
  - Paginación por `page` o `iterationNextToken`.
- **Cobertura:** contratos SARA (por encima de los umbrales UE) desde 2014. Desde 2023-10 en eForms, con mayor detalle (lotes, ganadores, NIF de organizaciones).
- **Licencia:** reutilización libre (Decisión 2011/833/UE).
- **Cruce:** nombre o identificador del comprador, nº de anuncio, NUTS. Con PLACSP se cruza por el número de expediente que figura en el anuncio y por el identificador del anuncio DOUE que PLACSP incluye.
- **Indicadores:**
  - "Contrato de valor estimado ≥ umbral SARA en PLACSP sin anuncio en TED" (art. 135 LCSP; Directiva 2014/24/UE);
  - discrepancias de importe o adjudicatario entre PLACSP y TED;
  - plazos de presentación inferiores al mínimo de la Directiva;
  - contratos con un único licitador (`received-submissions`) en SARA.
- **Esfuerzo:** medio. **Por qué alta:** es una fuente independiente de PLACSP para el segmento de más valor y permite detectar fallos de publicidad.

#### F10. TACRC — resoluciones de recursos especiales (CV por convenio) [NV] — Prioridad ALTA
- **Organismo:** Tribunal Administrativo Central de Recursos Contractuales (Ministerio de Hacienda). **La CV no tiene tribunal propio:** la GVA atribuye la competencia al TACRC por convenio. El vigente es de 25/05/2021 (BOE-A-2021-9218, https://boe.es/boe/dias/2021/06/02/pdfs/BOE-A-2021-9218.pdf), prorrogado en 2025 por cuatro años, y alcanza también a las corporaciones locales de la CV.
- **URL:**
  - Buscador: https://www.hacienda.gob.es/es-ES/Areas%20Tematicas/Contratacion/TACRC/Paginas/Resoluciones.aspx (hoy redirige a `portalmantenimiento.hacienda.gob.es`, igual que todo hacienda.gob.es).
  - Los PDF siguen el patrón `https://www.hacienda.gob.es/TACRC/Resoluciones/Año AAAA/Recurso NNNN-AAAA VAL NNN-AAAA (Res NNN) DD-MM-AAAA.pdf`. **El sufijo "VAL" identifica los recursos de la CV**, p. ej. `Recurso 0020-2025 VAL 6-2025 (Res 384) 13-03-2025.pdf`.
- **Datos:** resolución completa con órgano de contratación, expediente, recurrente, objeto y fallo (estimación, desestimación o inadmisión).
- **Formato:** PDF. Hay que obtener el índice desde el buscador.
- **Indicadores:**
  - "Órgano de contratación con recursos especiales estimados" (tasa de estimación por órgano);
  - "Contratos con adjudicación anulada";
  - "Pliegos anulados por criterios restrictivos o direccionados".
- **Norma:** arts. 44–60 LCSP.
- **Esfuerzo:** alto (índice + PDF + extracción del fallo). Prioridad alta por la señal de direccionamiento. **Hay que revalidar el acceso cuando hacienda.gob.es salga de mantenimiento.**

#### F8. Prohibiciones de contratar — ROLECE / Junta Consultiva de Contratación Pública del Estado [NV] — Prioridad ALTA
- **URLs:**
  - ROLECE: https://registrodelicitadores.gob.es/ (el certificado TLS no validó desde el entorno).
  - Página de prohibiciones de la JCCPE: https://www.hacienda.gob.es/es-ES/Areas%20Tematicas/Contratacion/Junta%20Consultiva%20de%20Contratacion%20Administrativa/Paginas/prohibicion.aspx (en mantenimiento).
  - Ficha ROLECE: https://www.hacienda.gob.es/es-ES/Areas%20Tematicas/Patrimonio%20del%20Estado/Contratacion%20del%20Sector%20Publico/Paginas/ROLECE.aspx
- **Datos (según la página de Hacienda indexada):** "Las prohibiciones de contratar … que figuran inscritas en el ROLECE pueden ser consultadas en su certificado de inscripción". No consta un listado abierto descargable. Hay que confirmar si la JCCPE publica un listado de prohibiciones declaradas.
- **Alternativas parciales:**
  - las prohibiciones impuestas por la CNMC (F17) y las publicadas en el BOE (sección III o V-B, resoluciones de la JCCPE);
  - las inhabilitaciones para subvenciones de la BDNS (F9).
- **Indicador:** "contrato adjudicado a empresa con prohibición de contratar vigente en la fecha de adjudicación" (arts. 71–73 LCSP).
- **Esfuerzo:** medio si existe el listado; alto si hay que reconstruirlo desde BOE y CNMC. Prioridad alta por impacto. **Pendiente de verificar.**

#### F17. CNMC — expedientes sancionadores (colusión en licitaciones) [V] — Prioridad MEDIA
- **URL:** buscador de expedientes: https://www.cnmc.es/buscador?f%5B0%5D=type%3Aexpediente
  - Ejemplo: S/0021/20 (julio de 2022), 203,6 M€ a seis grandes constructoras, con prohibición de contratar remitida a la JCCPE. Afecta a obras en la CV, como el CEIP de Alaquàs.
- **Formato:** HTML + PDF de resoluciones.
- **Indicadores:** "adjudicatario sancionado por cártel en licitaciones públicas" y "licitaciones de la CV con participantes del cártel durante el periodo infractor".
- **Norma:** Ley 15/2007 de Defensa de la Competencia (art. 1); art. 71.1.b LCSP.
- **Complemento:** la GVA tiene autoridad autonómica de competencia (Comissió de Defensa de la Competència, enlazada desde hisenda.gva.es). No la he verificado.
- **Esfuerzo:** medio (pocos expedientes relevantes y lista manual de NIF).

#### F31. Junta Superior de Contratación Administrativa (GVA) y Registro de Contratistas y Empresas Clasificadas de la CV [NV] — Prioridad BAJA
- **Norma:** Decreto 35/2018 del Consell, que regula la Junta Superior, el Registro Oficial de Contratos (cubierto por GVA Oberta) y el Registro de Contratistas (3.587 empresas activas a final de 2025, según la memoria de la Junta).
- **URLs:** las rutas probadas en hisenda.gva.es devolvieron 404. Hay que localizar la página vigente de la Junta (informes y memoria anual).
- **Plataforma de contratación de la GVA:** **no hay una plataforma separada**. Los perfiles de contratante de la GVA están alojados en PLACSP (hisenda.gva.es enlaza a la lista de perfiles en contrataciondelestado.es). El Registro Oficial de Contratos (REGCON) ya lo cubre otro agente.
- **Utilidad:** informes jurídicos de la Junta (criterios) y memoria anual con estadísticas (p. ej. 159 M€ en contratos Next Generation en 2025). Es contexto y no habilita indicadores por sí sola.

#### Contratos de emergencia DANA (complemento)
- **Dataset GVA** `eco-contratos-dana`: https://dadesobertes.gva.es/dataset/eco-contratos-dana (CSV/JSON/XML, actualizado a diario). Contiene los contratos del REGCON vinculados a la DANA desde el 29/10/2024, con `forma_de_adjudicacion`, importes, CPV y fechas de publicación en BOE, DOGV, DOUE y perfil.
- **Atención:** el NIF del adjudicatario aparece como `cif_nif_enmascarado`. Muestra en `data/raw/candidatas/gva_contratos_dana_head.csv`.
- **Solape:** forma parte del Registro de Contratos (agente de GVA Oberta). Lo señalo solo para que lo incluyan.
- **Indicadores:** "contrato de emergencia sin publicación posterior en perfil" (art. 120 LCSP y art. 63 LCSP) y concentración de adjudicatarios de emergencia.
- **Validación:** usar el informe especial de la Sindicatura (F12).

### 2.3 Fondos europeos

#### F19. Financial Transparency System (FTS) [V] — Prioridad MEDIA-BAJA
- **URL:** https://ec.europa.eu/budget/financial-transparency-system/. Descarga anual verificada:
  - https://ec.europa.eu/budget/financial-transparency-system/download/2024_FTS_dataset_en.xlsx (18,5 MB);
  - `…/2024_FTS_dataset_en.csv` (107 MB).
  - Catálogo en data.europa.eu (dataset `fts`).
- **Datos:** perceptores de fondos UE en **gestión directa e indirecta** (Horizon, LIFE, CEF…). **No cubre la gestión compartida** (FEDER, FSE, FEAGA, MRR).
- **Cruce:** nombre, ciudad, país, NUTS2. El identificador fiscal no es sistemático.
- **Indicador:** contexto de entidades valencianas que reciben fondos de varias fuentes, para detectar doble financiación con fondos regionales.
- **Esfuerzo:** medio (fuzzy matching de nombres).

#### F20. Kohesio + proyectos FEDER-FSE 2014–2020 de la CV (ICV) [P] — Prioridad MEDIA-BAJA
- **Kohesio:** https://kohesio.ec.europa.eu/ responde 200 (SPA Angular). `https://kohesio.ec.europa.eu/api/` muestra un Swagger UI vacío y las rutas probadas daban 404. **No he podido confirmar ni el endpoint ni la descarga masiva.** Según datos.gob.es tiene más de 1,5 M de proyectos y unos 500.000 beneficiarios del periodo 2014–2020. Existe un wrapper R de terceros (`eufundr`).
- **ICV (verificado):** dataset `fondos-europeos-feder-fse-2014-2020-en-la-comunitat-valenciana`, con WFS en `https://terramapas.icv.gva.es/20_FondosUE_wfs?service=WFS&request=GetCapabilities`, capa `ProyectosFEDERFSE.Todos` y salida GPKG. Actualización mensual, licencia CC-BY.
- **Lista de operaciones FEDER CV 2021–2027:** es obligatoria (art. 49.3 del Reglamento (UE) 2021/1060), pero **no la he localizado**. Hay que buscarla en la DG de Fondos Europeos de la GVA o en https://fondoseuropeos.gob.es (buscador de proyectos `/es-es/proyectos/Paginas/Buscador-Proyectos.aspx`, sin verificar exportación).
- **Indicadores:** concentración de operaciones FEDER en pocos beneficiarios; beneficiario FEDER que además es adjudicatario del mismo órgano gestor.

#### F21. Mecanismo de Recuperación (MRR / PRTR) [V parcial] — Prioridad MEDIA-BAJA
- **Lo verificado:**
  - Listado de los 100 mayores perceptores (PDF, 15/06/2026): https://planderecuperacion.gob.es/sites/default/files/2026-06/20261506_listado_100_mayores_perceptores.pdf
  - Fichas territoriales: https://planderecuperacion.gob.es/ejecucion/seguimiento-del-plan-de-recuperacion-por-comunidad-autonoma
  - Informe GVA de seguimiento MRR (diciembre de 2025, PDF; describe un visor Power BI con beneficiarios de subvenciones y licitaciones de la GVA y su SPI): https://presidencia.gva.es/documents/173776288/174053765/Informe_diciembre_2025.pdf/fe7271d6-9e8a-40ed-4ff2-a7234a6cfd4e
- **Lo que no existe en abierto (hasta donde he podido ver):** un listado completo de perceptores finales. ELISA es un visor de hitos, no de perceptores, y CoFFEE es interno.
- **Mejor vía práctica:** marcar la financiación MRR en los datos ya integrados: el campo de financiación UE de PLACSP, la marca MRR de la BDNS y el campo `finan_con_fondos_europeos` / `fondo_europeo` del REGCON GVA.
- **Indicadores:** contratos MRR con licitador único; adjudicatarios MRR con conflicto de interés (DACI, Orden HFP/1030/2021).

#### F22. FEGA — beneficiarios PAC [V] — Prioridad BAJA
- **URL:** https://www.fega.gob.es/es/datos-abiertos/consulta-de-beneficiarios-pac/descarga-de-ficheros (ZIP por ejercicio financiero; **solo 2024 y 2025**, porque la publicación se mantiene dos años).
- **Campos:** nombre o razón social, municipio, medida, importes y cofinanciación. **Sin NIF.** Las personas que perciben ≤ 1.250 € aparecen codificadas.
- **Norma:** Reglamento (UE) 2021/2116, arts. 98–100.
- **Uso:** marginal (cruce por nombre con BORME o cargos). La gestión de la PAC en la CV corresponde a la Conselleria de Agricultura, no a EELL.

### 2.4 Personas, entidades y poder político

#### F2. Partido gobernante por municipio (ICV / Argos) [V] — Prioridad ALTA
- **Dataset:** https://dadesobertes.gva.es/dataset/mapa-electoral-municipal-de-la-comunitat-valenciana-partidos-gobernantes-al-inicio-legislatura (CC-BY, modificado 2026-10-26).
- **WFS:** `https://terramapas.icv.gva.es/2001_PartidoGobernante?service=WFS&request=GetCapabilities`. Hay una capa por legislatura, de `ms:PartidoGobernante1979` a `ms:PartidoGobernante2023`. GetFeature responde en GML (JSON no está permitido) o GPKG.
- **Campos:** `cod_ine` (5 dígitos), `noms_mun`, `comarca`, `provincia`, `p_1979` … `p_2023` (**código numérico** de partido) y enlaces a la ficha Argos del municipio. Muestra en `data/raw/candidatas/icv_partido_gobernante_2023_sample.xml`.
- **Pendiente:**
  - obtener la tabla de códigos de partido: está en el visor o en Argos (`argos.gva.es` daba timeout);
  - el dato es **al inicio de la legislatura**, así que no recoge mociones de censura. Se puede complementar con F29 o con los BOP.
- **Indicadores:** gasto, contratos menores y subvenciones por partido gobernante; cambios de proveedor tras un cambio de gobierno (2019 y 2023); subvenciones de la GVA o de diputaciones a ayuntamientos del mismo color político (sesgo partidista en transferencias).
- **Esfuerzo:** bajo. **Por qué alta:** lo pide expresamente el proyecto y es la clave para cualquier análisis por legislatura.

#### F3. Resultados de elecciones locales por mesa (GVA) [V] — Prioridad ALTA
- **Datasets:**
  - `pre-result-elec-local-2019` (CSV): https://dadesobertes.gva.es/dataset/808af71e-a732-43b4-96fa-d1a763ce07ed/resource/5a90c175-2f1f-470d-a455-d3cc052bda45/download/resultados-elecciones-locales-1-2019.csv
  - `pre-result-elec-local-2023` (ODS): https://dadesobertes.gva.es/dataset/99285778-0da9-48bb-be19-cde1630b8a45/resource/c05778c0-9ca4-4274-a5bb-fa48c514184d/download/resultados-elecciones-locales_2023.ods
  - Hay 46 datasets electorales en total: autonómicas, generales, europeas y locales desde 2015 o antes.
- **Campos (2019):** `ANYO; COD_PROV; COD_COMARCA; COD_MUNICIPIO (INE sin ceros, p. ej. 3001); MUNICIPIO; DISTRITO; SECCION; MESA; CENSO; VOTANTES; …; CANDIDATO_SIGLAS; CANDIDATO_DESC; VOTOS`. Muestra en `data/raw/candidatas/gva_elec_local_2019_head.csv`.
- **Limitación:** son votos por candidatura. **No incluyen concejales electos ni nombres.** El número de concejales se puede calcular con la regla D'Hondt (art. 180 LOREG) y el número de concejales por población (art. 179 LOREG).
- **Indicadores:** mayoría absoluta del gobierno (menor control plenario); margen electoral; nivel de competencia política como variable de riesgo.
- **Licencia:** CC-BY. Esfuerzo bajo.

#### F30. Infoelectoral (Ministerio del Interior) [NV] — Prioridad MEDIA-BAJA
- **URL:** https://infoelectoral.interior.gob.es/es/elecciones-celebradas/area-de-descargas/. El patrón conocido de los ZIP es `…/estaticos/docxl/apliextr/04AAAAMM_MUN.zip` (04 = municipales). **Todo devuelve 403 (WAF anti-bot)** desde el entorno, también con WebFetch.
- **Datos:** ficheros .DAT de ancho fijo. Según la documentación indexada incluyen candidaturas, candidatos y electos. Es la fuente oficial primaria de la que derivan F3.
- **Uso:** obtener los **nombres de alcaldes y concejales electos** para cruzarlos con BORME (cargos en sociedades adjudicatarias). Requiere descarga manual o desde otra red.

#### F29. Registro de Entidades Locales / Consulta de alcaldes y concejales [NV] — Prioridad MEDIA
- **URLs:**
  - REL: https://ssweb.seap.minhap.es/REL/ (403 con curl y con WebFetch).
  - Consulta de concejales: https://concejales.redsara.es/consulta/ (HTTP 200, pero muestra "Servicio en mantenimiento").
- **Datos esperados:** alcalde y concejales vigentes por municipio, con partido y fechas de toma de posesión, lo que recoge cambios a mitad de mandato y mociones de censura. También la composición de mancomunidades.
- **Indicador:** conflicto de interés "concejal o alcalde que es administrador en BORME de una empresa adjudicataria o beneficiaria del mismo ayuntamiento" (art. 76 LRBRL; arts. 64 LCSP y 23 Ley 40/2015).
- **Revalidar.** Tratar los datos personales con minimización: solo cargos públicos y en su condición de tales.

#### F5. Registro de Grupos de Interés de la CV (REGIA) [V] — Prioridad ALTA
- **Datasets (CC-BY, actualizados 2026-12-06):**
  - `sec-regia-grupos`: https://dadesobertes.gva.es/dataset/sec-regia-grupos, con `sec_regia_grupos.csv` (nombre, num_regia, **nif**, fecha de inscripción, categoría, tipo de organización, ámbitos de actuación e interés), `sec_regia_grupos_clientes.csv` y `sec_regia_grupos_aportaciones.csv`.
  - `sec-regia-actividades`: https://dadesobertes.gva.es/dataset/sec-regia-actividades, con los ficheros de actividades de influencia (reuniones), altos cargos (`id_reunion; cargo`), funcionarios y grupos.
- **Muestras:** `data/raw/candidatas/gva_regia_grupos_head.csv` y `gva_regia_actividades_altos_cargos_head.csv`.
- **Norma:** Ley 25/2018, reguladora de la actividad de los grupos de interés de la CV, y su desarrollo reglamentario.
- **Indicadores:**
  - "Empresa o grupo (o cliente de un grupo) que se reúne con un alto cargo y en los N meses siguientes recibe un contrato o subvención del órgano de ese cargo";
  - "Contratista o beneficiario frecuente que no está inscrito en REGIA pero actúa como grupo de interés".
- **Cruce:** NIF con PLACSP, BDNS y REGCON; cargo con altos cargos (GVA Oberta).
- **Esfuerzo:** bajo.

#### F7. Registros de Fundaciones, Asociaciones y Cooperativas de la CV [V] — Prioridad ALTA
- **Fundaciones:** `soc-fundaciones-2023` (CSV), https://dadesobertes.gva.es/dataset/soc-fundaciones-2023
  - Campos: `n_reg; fundacion; cif; fecha_inscripcion; fecha_extincion; actividad; …; cod_municipio; municipio; provincia`.
  - Hay también `soc-fundaciones-2022`.
- **Asociaciones:** `soc-asociaciones-v2` (CSV/JSON/XML, actualizado a diario), https://dadesobertes.gva.es/dataset/soc-asociaciones-v2
  - Campos: denominación, ámbito, municipio, actividad, `fecha_inscripcion`, `fecha_disolucion`, `situacion`, `utilidad_pub`…
  - **Sin NIF:** el cruce con la BDNS se hace por nombre y municipio.
- **Cooperativas:** `soc-cooperativas-2020…2026` (CSV mensual), https://dadesobertes.gva.es/dataset/soc-cooperativas-2026
  - Campos: `CD_NIF` (a menudo vacío en la muestra), razón social, clave registral, domicilio, municipio, clase.
- **Muestras:** `data/raw/candidatas/gva_fundaciones_2023_head.csv`, `gva_asociaciones_head.csv` y `gva_cooperativas_202611_head.csv`.
- **Indicadores:**
  - "Subvención o contrato a entidad inscrita menos de X meses antes de la concesión";
  - "Beneficiario con fecha de extinción o disolución anterior al pago";
  - "Varias entidades beneficiarias con el mismo domicilio";
  - "Entidad sin ánimo de lucro con subvenciones nominativas recurrentes de un mismo ayuntamiento".
- **Norma:**
  - Ley 8/1998 de Fundaciones de la CV;
  - Ley 14/2008 de Asociaciones de la CV;
  - Ley 38/2003 General de Subvenciones (art. 13: requisitos de los beneficiarios).
- **Esfuerzo:** bajo (las asociaciones requieren matching por nombre).

#### F33. Declaraciones de bienes e intereses [P] — Prioridad BAJA
- **Corts Valencianes:** portal de transparencia en https://www.cortsvalencianes.es/es/parlament-obert/transparencia (200). No he localizado el registro de intereses de diputados.
- **Ayuntamientos:** las declaraciones de bienes y actividades se publican en cada sede o portal de transparencia (p. ej. https://www.alicante.es/es/gobierno-abierto/transparencia/declaraciones-de-bienes-y-actividades). Son PDF, heterogéneas y repartidas entre 542 ayuntamientos.
- **Norma:** art. 75.7 LRBRL (los registros de intereses son públicos).
- **Uso:** investigación caso a caso, no ingesta masiva.

### 2.5 Hacienda local, deuda y pagos

#### F14. PMP y morosidad de las EELL (Hacienda) [NV] — Prioridad MEDIA
- **URL conocida:** https://www.hacienda.gob.es/es-ES/CDI/Paginas/PeriodoMedioPago/PeriodoMedioPago.aspx (hoy redirige a `portalmantenimiento.hacienda.gob.es`). Guía metodológica: `https://www.hacienda.gob.es/Documentacion/Publico/DGCFEL/PMP/GuiaPMP.pdf`.
- **Datos esperados:** PMP mensual de las 157 entidades del modelo de cesión (en la CV, capitales y grandes municipios) y PMP trimestral del resto, por entidad. Hay que confirmar el formato: históricamente se publicaba un XLSX por periodo.
- **Indicadores:** "PMP > 30 días de forma persistente" (Ley 3/2004 y LO 2/2012, art. 13.6; RD 635/2014). Combinado con reconocimientos extrajudiciales de crédito, apunta a gasto sin crédito o sin contrato.
- **Complemento:** el dataset `eco-pmp-subvenciones` de la GVA (PMP a beneficiarios de subvenciones desde 2024; CSV/JSON/XLSX/XML) en dadesobertes.

#### F15. Deuda viva de las EELL [NV] — Prioridad MEDIA
- **URL conocida:** https://www.hacienda.gob.es/es-ES/CDI/Paginas/SistemasFinanciacionDeuda/InformacionEELLs/DeudaViva.aspx (en mantenimiento). Hay informes anuales en PDF con listado municipal, p. ej. `…/InformacionEELLs/2025/informe-deuda-viva-2025-total.pdf`.
- **Indicadores:** ratio de deuda viva sobre ingresos corrientes > 110 % (art. 53 TRLRHL; necesidad de autorización); evolución anómala del endeudamiento. Con CONPREL se calcula en parte, pero esta es la cifra oficial.

#### Inventario de entes del sector público (INVENTE / Inventario de entes locales) [NV]
- El campo `codigoInvente` ya aparece en la BDNS. El inventario de Hacienda (hacienda.gob.es, en mantenimiento) permitiría mapear los entes dependientes (sociedades, consorcios, fundaciones públicas) a su administración matriz. Complementa F28. **Revalidar.**

#### OIReScon — Informe anual de supervisión de la contratación [NV]
- PDF anual (p. ej. `https://www.hacienda.gob.es/rsc/oirescon/informe-anual-supervision-2026/ias2026-modulo2.pdf`). Tiene estadísticas por CCAA sobre menores, procedimientos sin publicidad y Next Generation. Sirve de contexto y referencia (benchmarks). Prioridad baja.

### 2.6 Subvenciones (complementos a BDNS)

#### F6. Ayudas y subvenciones concedidas por la GVA y ayudas DANA [V] — Prioridad ALTA
- **Datasets:**
  - `eco-gvo-subv-2019…2026` (CSV mensual), p. ej. https://dadesobertes.gva.es/dataset/eco-gvo-subv-2025
  - `eco-ayudas-dana` (CSV/JSON/XML, actualizado a diario): solicitudes por municipio y ayudas y subvenciones relacionadas con la DANA (concedido y pagado por expediente-tipo).
- **Campos (subvenciones):** `fecha_concesion; beneficiario (NIF); nombre; cod_convocatoria (= código BDNS); convocatoria; tipo_beneficiario; finalidad; concedente; tipo_concesion; capitulo; linea; importe; pagado; reintegros; devoluciones; …; base_reguladora; imp_financ_local/auton/…`.
- **Muestras:** `data/raw/candidatas/gva_subv_202501_head.csv` y `gva_ayudas_dana_head.csv`.
- **Por qué no es redundante con la BDNS:**
  - añade **importe pagado, reintegros y devoluciones**;
  - añade la línea presupuestaria (cruce con NEFIS);
  - añade el tipo de concesión (directa o nominativa frente a concurrencia).
- **Indicadores:**
  - "Concesión directa (art. 22.2.c LGS) recurrente al mismo beneficiario";
  - "Beneficiario con reintegros" (señal de irregularidad);
  - "Pagado > concedido";
  - discrepancias con la BDNS (concesiones no comunicadas, art. 20 LGS).
- **Esfuerzo:** bajo (mismo portal CKAN ya integrado).

#### F9. BDNS — sanciones e inhabilitaciones [V] — Prioridad ALTA (coste casi nulo)
- **Endpoint:** `GET https://www.infosubvenciones.es/bdnstrans/api/sanciones/busqueda?vpd=GE&page=0&pageSize=…`. Muestra en `data/raw/candidatas/bdns_sanciones_sample.json`.
- **Campos:** `sancionado` ("NIF RAZÓN SOCIAL"), `infraccion` (artículo LGS), `importeMulta`, `fechaSancion`, `inicioInhabilitacion`, `finInhabilitacion`, convocatoria y órgano.
- **Volumen:** solo **4 registros** en la consulta realizada. Parece que la BDNS publica únicamente las sanciones vigentes (art. 20.8.c LGS). Por eso conviene descargarla periódicamente y guardar el histórico.
- **Indicador:** "beneficiario o adjudicatario con inhabilitación para obtener subvenciones o contratar vigente" (art. 58–59 LGS; art. 71.1.b LCSP cuando procede).
- **Otro endpoint útil de la misma API:** `/partidospoliticos/busqueda`, con subvenciones a partidos y fundaciones vinculadas.

### 2.7 Judicial y sancionador

#### F23. CENDOJ [NV] — Prioridad MEDIA-BAJA
- **URL:** https://www.poderjudicial.es/search/indexAN.jsp. Dio 200 en la primera prueba y después 500 o 403, también con WebFetch.
- **Uso:** búsqueda manual de sentencias (TSJCV, Audiencias Provinciales de Alicante, Castellón y Valencia, Juzgados de lo Penal) por prevaricación (art. 404 CP), malversación (arts. 432–435), fraude (art. 436), tráfico de influencias (arts. 428–430) y negociaciones prohibidas (arts. 439–441).
- **Datos:** sentencias seudonimizadas (personas físicas anonimizadas; entidades públicas visibles).
- **Licencia:** la reutilización está sujeta a las condiciones del CGPJ. **No he podido leerlas hoy.** La descarga masiva automatizada no está permitida sin acuerdo.
- **Uso recomendado:** capa de contexto curada a mano (entidad, año, tipo de delito, fallo, ROJ), no ingesta.

#### F24. CGPJ — Repositorio de datos sobre procesos por corrupción [P] — Prioridad BAJA
- **URL:** https://www.poderjudicial.es/cgpj/es/Temas/Transparencia/Repositorio-de-datos-sobre-procesos-por-corrupcion/ (200). Subpágina "Ficheros reutilizables" con filtros por año (2015–2026) y trimestre; la lista se carga por JS y no he visto los ficheros.
- **Datos:** procesos con apertura de juicio oral, personas condenadas y población reclusa por delitos de corrupción, actualizados trimestralmente. Agregados y **sin identificación de entidades**.
- **Uso:** contexto territorial.

#### EDES — Early Detection and Exclusion System (UE) [P] — Prioridad BAJA
- **URL:** https://commission.europa.eu/strategy-and-policy/eu-budget/how-it-works/annual-lifecycle/implementation/anti-fraud-measures/edes/edes-database_en
- **Datos:** solo los casos cuya publicación se decidió (exclusiones o sanciones financieras vigentes). Pocos registros.
- **Indicador:** adjudicatario excluido de fondos UE.

### 2.8 Boletines

#### F18. BOE — API de sumario diario [V] — Prioridad MEDIA
- **URL:** `https://www.boe.es/datosabiertos/api/boe/sumario/AAAAMMDD`, con la cabecera `Accept: application/json` (sin ella devuelve 400). Documentación: https://www.boe.es/datosabiertos/api/api.php. Muestra en `data/raw/candidatas/boe_sumario_20240115.json`.
- **Secciones:** 1, 2A (nombramientos, situaciones e incidencias), 2B, 3, 4, 5A (contratación del sector público), 5B (otros anuncios oficiales) y 5C.
- **Indicadores:**
  - nombramientos y ceses de cargos estatales relacionados (para cruzar con BORME);
  - anuncios 5B de la JCCPE o de ministerios sobre prohibiciones de contratar o sanciones (alimenta F8);
  - anuncios de formalización 5A de entes estatales con actuación en la CV.
- **Licencia:** reutilización libre (aviso legal del BOE). Esfuerzo bajo. Complementa la legislación consolidada ya integrada.

#### F25. Boletines Oficiales de la Provincia [V portales / sin API] — Prioridad MEDIA-BAJA
- **Valencia:** https://bop.dival.es/bop/ (JSF/PrimeFaces). El enlace "CSV" del menú es el **Código Seguro de Verificación**, no datos abiertos. Ofrece suscripción y buscador, sin RSS ni API documentados.
- **Castellón:** https://bop.dipcas.es/PortalBOP/ con buscador en `/PortalBOP/buscador/`. Los anuncios se descargan por `https://bop.dipcas.es/PortalBOP/api/descargarAnuncio/es/{id}` (API no documentada que expone los PDF).
- **Alicante:** https://sede.diputacionalicante.es/consultas-bop/ (formulario por fecha y tipo de organismo; sumario y BOP completo).
- **Contenido relevante:** aprobación y modificación de presupuestos, expedientes de modificación de crédito, reconocimientos extrajudiciales, subvenciones nominativas, convenios, ordenanzas, nombramientos de personal eventual y de cargos con dedicación (art. 75.5 LRBRL), RPT.
- **Indicadores:** "modificaciones de crédito numerosas o tardías"; "personal eventual por encima del límite del art. 104 bis LRBRL"; "dedicaciones exclusivas y retribuciones de cargos".
- **Esfuerzo:** alto (scraping + PDF + clasificación de anuncios). Hay que priorizar el texto de los sumarios.

### 2.9 Datos abiertos municipales

#### F26. Portales municipales [V parcial] — Prioridad MEDIA-BAJA
- **València (CKAN):** https://opendata.vlci.valencia.es/ (API `api/3/action/package_search` operativa, CC-BY). Datasets relevantes verificados:
  - `subvenciones-nominativas` (2023–2025, CSV);
  - `presupuesto-de-gastos`, `estructura-del-gasto-ordinario`, `presupuestos-de-organismos-autonomos`;
  - `caja_fija` (anticipos de caja fija 2022–2024).
  - Contratos menores: el portal de Gobierno Abierto https://www.valencia.es/web/gobierno-abierto/cas/las-cuentas-claras/contratos-y-convenios/contratos/contratos-menores (exportación desde la página; formato no confirmado).
- **Alicante:** https://www.alicante.es/es/contenidos/contratos-del-ayuntamiento-ano-2025 publica **ODS trimestrales de contratos menores** (p. ej. `…/202603/informe-menores-4trim.ods`, verificado), listados de contratos formalizados y las principales empresas de obras. Hay páginas equivalentes para 2023 y 2024.
- **No accesibles o no localizados:**
  - `datosabiertos.alicante.es` y `opendata.alicante.es` (timeout);
  - `datosabiertos.elche.es` (timeout; elche.es/transparencia responde 200);
  - `dadesobertes.castello.es` y `datosabiertos.castello.es` (timeout; castello.es da 403).
- **Plataformas comunes:** los perfiles de contratante de muchos ayuntamientos están en PLACSP (ya integrado). Gobierto (contratos.gobierto.es) es un agregador privado que reutiliza PLACSP: no es fuente oficial y **no se recomienda** como origen. No he identificado una plataforma común de datos abiertos para los pequeños municipios de la CV.
- **Indicadores:** contratos menores municipales que no aparecen en PLACSP (incumplimiento del art. 63.4 LCSP); subvenciones nominativas recurrentes; uso de caja fija para eludir la contratación.

---

## 3. Fuentes que no pude verificar (resumen)

| Fuente | Motivo | Qué hacer |
|---|---|---|
| hacienda.gob.es: TACRC, prohibiciones de contratar (JCCPE), ROLECE, PMP EELL, deuda viva, INVENTE, OIReScon | Todo el dominio redirige a `portalmantenimiento.hacienda.gob.es` (mantenimiento), tanto con curl como con WebFetch | Revalidar más adelante. CONPREL (en `serviciostelematicosext.hacienda.gob.es`) sí responde |
| registrodelicitadores.gob.es (ROLECE) | Timeout con curl; certificado TLS no verificable con WebFetch | Probar desde otro entorno. No forcé conexiones inseguras |
| infoelectoral.interior.gob.es | 403 (WAF anti-bot) en HTML y ZIP | Descarga manual; mientras tanto, usar F3 (GVA) |
| ssweb.seap.minhap.es/REL y concejales.redsara.es | 403 y "Servicio en mantenimiento" | Revalidar. Es clave para tener los nombres de los cargos electos |
| CENDOJ | 500/403 intermitentes | Uso manual |
| Kohesio (API y descarga masiva) | El Swagger no carga y las rutas probadas dan 404 | Revisar la documentación oficial o data.europa.eu |
| Lista de operaciones FEDER CV 2021–2027 | No localizada | Buscar en la DG de Fondos Europeos de la GVA |
| INVENS (XLSX) | El enlace de la página devuelve HTML | Localizar el enlace vigente |
| Junta Superior de Contratación / Registro de Contratistas CV | Rutas probadas en hisenda.gva.es con 404 | Localizar la URL vigente |
| Portales de datos abiertos de Alicante, Elche y Castellón | Timeout o 403 | Revalidar; Alicante publica ODS en su web principal |
| Argos (argos.gva.es) | Timeout | Necesario para los códigos de partido de F2 |
| Comissió de Defensa de la Competència CV | No visitada | Pendiente |
| Registro de intereses de las Corts | No localizado en la web | Pendiente |

## 4. Muestras guardadas (`data/raw/candidatas/`)

- `ted_search_sample.json`: respuesta de la API TED v3 (3 anuncios de la CV; total 18.527 desde 2024).
- `bdns_sanciones_sample.json`: endpoint de sanciones de la BDNS.
- `boe_sumario_20240115.json`: sumario del BOE en JSON.
- `icv_partido_gobernante_2023_sample.xml`: 1 municipio del WFS de partido gobernante.
- `gva_*_head.csv`: primeros 6 KB de REGIA (grupos y altos cargos), fundaciones, asociaciones, cooperativas, subvenciones GVA, ayudas DANA, contratos DANA y elecciones locales 2019.
- `sindicatura_control_intern_2024_annexI_extracto.txt`: extracto del Annex I (ACO/OFP/AI por entidad).
