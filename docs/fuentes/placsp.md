# PLACSP — Plataforma de Contratación del Sector Público

Código: `ingest/placsp.py` · Tests: `tests/test_placsp.py` (fixture `tests/fixtures/placsp/muestra.atom`, 7 entries reales + 2 borrados, 150 KB).
Reconocimiento hecho el 2026-12-10 con los ZIP de noviembre de 2026.

## 1. URLs

Base: `https://contrataciondelsectorpublico.gob.es/sindicacion/` (el dominio antiguo `contrataciondelestado.es` aparece en los `id`/enlaces de los datos).

| tipo (`FEEDS`) | Contenido | ZIP mensual | ZIP anual | Feed vivo |
|---|---|---|---|---|
| `licitaciones` | Licitaciones de perfiles alojados en PLACSP (sin menores) | `sindicacion_643/licitacionesPerfilesContratanteCompleto3_YYYYMM.zip` | `…_YYYY.zip` | `sindicacion_643/licitacionesPerfilesContratanteCompleto3.atom` |
| `agregadas` | Licitaciones de plataformas autonómicas agregadas (sin menores) | `sindicacion_1044/PlataformasAgregadasSinMenores_YYYYMM.zip` | `…_YYYY.zip` | `sindicacion_1044/PlataformasAgregadasSinMenores.atom` |
| `menores` | Contratos menores de perfiles alojados en PLACSP | `sindicacion_1143/contratosMenoresPerfilesContratantes_YYYYMM.zip` | `…_YYYY.zip` | `sindicacion_1143/contratosMenoresPerfilesContratantes.atom` |

- Hay ZIP **mensuales también para años cerrados** (comprobado 202406, 202401, 202512) y **anuales** (comprobado 2012, 2018, 2019, 2024, 2025, 2026 en curso). El mes en curso (202612) ya existe con datos parciales.
- Ojo: el nombre lleva `licitaciones…` (con *es*). `licitacionPerfiles…` devuelve una página de error.
- Página informativa: hacienda.gob.es → Gobierno Abierto → Datos abiertos → "Licitaciones publicadas en la PLACSP" (desde el entorno de trabajo devolvía una página de redirección; las URLs anteriores se han verificado directamente).
- Listas de códigos CODICE: `https://contrataciondelestado.es/codice/cl/<versión>/<Lista>.gc` (Genericode XML).

Uso:

```python
from ingest import placsp

p = placsp.download_zip("licitaciones", 2026, 11)  # data/raw/placsp/…_202611.zip
for e in placsp.iter_cv(p):
    ...  # streaming + filtro CV
ultimas = placsp.latest_versions(placsp.iter_entries(p))  # dedup por id
placsp.list_files(
    ["menores"], dt.date(2019, 1, 1), monthly=False
)  # anuales + mensuales del año en curso
```
CLI: `uv run python -m ingest.placsp licitaciones 2026 11`.

## 2. Formato

ZIP → varios ficheros `.atom` (ATOM 1.0, páginas encadenadas con `rel="next"`), cada `<entry>` contiene un `cac-place-ext:ContractFolderStatus` (CODICE 2.x). Espacios de nombres:

- `cbc` = `urn:dgpe:names:draft:codice:schema:xsd:CommonBasicComponents-2`
- `cac` = `urn:dgpe:names:draft:codice:schema:xsd:CommonAggregateComponents-2`
- `cbc-place-ext`, `cac-place-ext` = `urn:dgpe:names:draft:codice-place-ext:schema:xsd:Common{Basic,Aggregate}Components-2`
- `at` = `http://purl.org/atompub/tombstones/1.0` (`at:deleted-entry`, motivo p. ej. `CERRADA`)

**Versionado:** cada `<entry>` es una *instantánea* del expediente al publicarse un cambio. El mismo `id` aparece varias veces (en nov-2026: 60 554 entries → 39 375 ids únicos en licitaciones). Hay que deduplicar por `id` quedándose con el `updated` más reciente (`latest_versions`). Un ZIP mensual contiene las actualizaciones de ese mes, **incluidas las de expedientes antiguos** (p. ej. modificaciones en 2026 de un contrato de 2022): para reconstruir el estado actual hay que procesar toda la serie.

**Empates de fecha.** El almacén elige una sola versión para el estado, el importe, los adjudicatarios, los resultados y las modificaciones. Compara los instantes con su huso horario. Solo en caso de empate aplica el orden de prioridad del Observatorio, de mayor a menor, `ANUL`, `RES`, `ADJ`, `EV`, `PUB`, `PRE`. Si también coincide el estado, conserva la última aparición en los extractos ordenados. Una rectificación posterior prevalece siempre, aunque devuelva el expediente a una fase anterior. Para reconstruir el primer anuncio y el último plazo de presentación se sigue consultando todo el historial.

El [expediente 20416018 de La Fe](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=MBm6G8X9XVZ4zIRvjBVCSw%3D%3D) aparece dos veces en el [archivo de septiembre de 2026](https://contrataciondelsectorpublico.gob.es/sindicacion/sindicacion_643/licitacionesPerfilesContratanteCompleto3_202609.zip) con el mismo `updated` del 14 de septiembre. La entrada resuelta incluye el adjudicatario y 242,36 € sin IVA. La pendiente carece de ambos. El asiento 2026-26873 del registro autonómico coincide en expediente y proveedor. Ambas fuentes se muestran por separado.

## 3. Campos y ruta XML

Rutas relativas a `entry/cac-place-ext:ContractFolderStatus` (CFS) salvo indicación.

| Campo (dict) | Ruta XML | Notas |
|---|---|---|
| `id`, `link`, `updated`, `titulo`, `resumen` | `entry/{id,link@href,updated,title,summary}` | `id` termina en el identificador numérico PLACSP |
| `expediente` | `cbc:ContractFolderID` | |
| `estado_code` | `cbc-place-ext:ContractFolderStatusCode` | PRE, PUB, EV, ADJ, RES, ANUL |
| `organo.nombre` | `cac-place-ext:LocatedContractingParty/cac:Party/cac:PartyName/cbc:Name` | |
| `organo.nif` / `dir3` / `id_plataforma` | `…/cac:Party/cac:PartyIdentification/cbc:ID[@schemeName=NIF|DIR3|ID_PLATAFORMA]` | agregadas: `ID_OC_PLAT` |
| `organo.municipio`, `codigo_postal`, `direccion`, `pais` | `…/cac:Party/cac:PostalAddress/{cbc:CityName, cbc:PostalZone, cac:AddressLine/cbc:Line, cac:Country/cbc:IdentificationCode}` | vacío en agregadas |
| `organo.tipo_code`, `actividad_code` | `LocatedContractingParty/cbc:ContractingPartyTypeCode`, `cbc:ActivityCode` | |
| `organo.jerarquia` | cadena `cac-place-ext:ParentLocatedParty/cac:PartyName/cbc:Name` (anidada) | p. ej. `[Agullent, Ayuntamientos, Valencia, Comunidad Valenciana, ENTIDADES LOCALES, Sector Público]` |
| `organo.plataforma_agregadora` | `…/cac:Party/cac:AgentParty/cac:PartyName/cbc:Name` | solo `agregadas` |
| `objeto` | `cac:ProcurementProject/cbc:Name` | |
| `tipo_contrato_code` | `cac:ProcurementProject/cbc:TypeCode` | 1 Suministros, 2 Servicios, 3 Obras, 21/22/31/32 concesiones… |
| `cpv` (lista) | `cac:ProcurementProject/cac:RequiredCommodityClassification/cbc:ItemClassificationCode` | |
| `presupuesto_sin_iva` / `presupuesto_con_iva` | `cac:ProcurementProject/cac:BudgetAmount/cbc:TaxExclusiveAmount` / `cbc:TotalAmount` | |
| `valor_estimado` | `cac:ProcurementProject/cac:BudgetAmount/cbc:EstimatedOverallContractAmount` | |
| `nuts_ejecucion`, `lugar_ejecucion`, `municipio_ejecucion`, `cp_ejecucion` | `cac:ProcurementProject/cac:RealizedLocation/{cbc:CountrySubentityCode, cbc:CountrySubentity, cac:Address/…}` | lugar de **ejecución**, no del órgano |
| `duracion`, `fecha_inicio`, `fecha_fin` | `cac:ProcurementProject/cac:PlannedPeriod/…` | `@unitCode` DAY/MON/ANN |
| `procedimiento_code` | `cac:TenderingProcess/cbc:ProcedureCode` | 1 Abierto, 2 Restringido, **3 Negociado sin publicidad**, 4 Neg. con publicidad, 6 Menor, 7 Derivado AM, 9 Abierto simplificado, 13 Lic. con negociación, 100 Normas internas… |
| `tramitacion_code` | `cac:TenderingProcess/cbc:UrgencyCode` | 1 Ordinaria, **2 Urgente, 3 Emergencia** |
| `sistema_contratacion_code`, `sujeto_regulacion_armonizada` | `cac:TenderingProcess/cbc:ContractingSystemCode`, `cbc:OverThresholdIndicator` | |
| `fecha_fin_ofertas` | `cac:TenderingProcess/cac:TenderSubmissionDeadlinePeriod/{cbc:EndDate,cbc:EndTime}` | |
| `avisos` / `fecha_publicacion*` | `cac-place-ext:ValidNoticeInfo/{cbc-place-ext:NoticeTypeCode, cac-place-ext:AdditionalPublicationStatus/{cbc-place-ext:PublicationMediaName, cac-place-ext:AdditionalPublicationDocumentReference/cbc:IssueDate}}` | DOC_PIN, DOC_CN (anuncio licitación), DOC_CD (pliegos), DOC_CAN_ADJ (adjudicación), DOC_FORM (formalización), DOC_MOD (modificación), DESISTIMIENTO, RENUNCIA. `fecha_publicacion` = 1ª fecha de DOC_CN/PIN/CD (si no, la 1ª de cualquier aviso) |
| `lotes[]` | `cac:ProcurementProjectLot/{cbc:ID, cac:ProcurementProject/…}` | |
| `resultados[]` | `cac:TenderResult` (uno por lote) | |
| ↳ `lote` | `cac:AwardedTenderedProject/cbc:ProcurementProjectLotID` | |
| ↳ `resultado_code` | `cbc:ResultCode` | 3/6/7 desierto, 4 desistimiento, 5 renuncia, 8 adjudicado, 9 formalizado |
| ↳ `fecha_adjudicacion` | `cbc:AwardDate` | |
| ↳ **`n_ofertas`** | `cbc:ReceivedTenderQuantity` | también `n_ofertas_pyme` (`SMEsReceivedTenderQuantity`) |
| ↳ `oferta_minima` / `oferta_maxima` | `cbc:LowerTenderAmount` / `cbc:HigherTenderAmount` | útil para detectar bajas/coberturas |
| ↳ `adjudicatario_pyme`, `ofertas_anormalmente_bajas` | `cbc:SMEAwardedIndicator`, `cbc:AbnormallyLowTendersIndicator` | |
| ↳ **`adjudicatarios[]` (nombre, NIF)** | `cac:WinningParty/{cac:PartyName/cbc:Name, cac:PartyIdentification/cbc:ID[@schemeName]}` | schemeName `NIF` u `OTROS`; `nif_norm` normalizado (None si anonimizado) |
| ↳ `importe_sin_iva` / `importe_con_iva` | `cac:AwardedTenderedProject/cac:LegalMonetaryTotal/{cbc:TaxExclusiveAmount, cbc:PayableAmount}` | |
| ↳ `contrato_id`, `fecha_formalizacion` | `cac:Contract/{cbc:ID, cbc:IssueDate}` | |
| agregados | — | `importe_adjudicacion_sin_iva` (suma lotes), `n_ofertas_min/max` (solo resultados con adjudicatario), `adjudicatarios` únicos, `fecha_adjudicacion`/`fecha_formalizacion` (mínimas) |
| `modificaciones[]` | `cac:ContractModification/{cbc:ID, cbc:ContractID, cbc:Note, cbc:ContractModificationDurationMeasure, cbc:FinalDurationMeasure, cac:ContractModificationLegalMonetaryTotal/cbc:TaxExclusiveAmount, cac:FinalLegalMonetaryTotal/cbc:TaxExclusiveAmount}` | ¡namespace `cac`, no `cac-place-ext`! |

No extraído (disponible si hace falta): criterios de adjudicación (`AwardingTerms`), solvencia, documentos/pliegos (URLs), subcontratación, `ReceivedAppealQuantity` (recursos), fondos UE (`FundingProgramCode`).

## 4. Filtro Comunitat Valenciana (`cv_motivo`, `es_cv`, `iter_cv`)

Criterio que funciona, en orden:

1. **`jerarquia`** — algún `ParentLocatedParty` se llama "Comunidad Valenciana"/"Comunitat Valenciana". Es la clasificación interna de PLACSP y cubre Generalitat (consellerias, departamentos de salud…), sector público autonómico (empresas, fundaciones, consorcios, universidades, instituciones) y **entidades locales de las 3 provincias** (`… > Valencia|Alicante|Castellón > Comunidad Valenciana > ENTIDADES LOCALES`). Captura el 93 % (licitaciones) y el 99 % (menores) de los registros atribuidos a la CV; el resto entra por (3).
2. **`dir3`** — DIR3 del órgano `A10…` (Generalitat) o `L02000003/12/46` (diputaciones). Red de seguridad; en la muestra no añade nada a (1).
3. **`cp`** — código postal del órgano 03xxx/12xxx/46xxx. Añade **órganos estatales con sede en la CV** (Autoridades Portuarias, AENA aeropuertos, CH Júcar, Defensa, TGSS, AEAT, mutuas, Demarcación de Carreteras…) y alguna fundación universitaria sin jerarquía CV. `es_cv(rec, incluir_solo_cp=False)` los excluye.

Descartados: **NUTS** (`RealizedLocation` es el lugar de ejecución, a veces solo "ES" o "ES52", y órganos de fuera ejecutan en ES52); **DIR3 de ayuntamientos** (`L01PPMMM…`): hay códigos mal asignados en origen (p. ej. `L01121421` asignado al Ayto. de Lascuarre, Huesca, CP 22566) y el 30 % (licitaciones) / 43 % (menores) de registros CV no traen DIR3 del órgano (muchos de la GVA tampoco).

## 5. Muestra noviembre 2026 (`data/raw/placsp/*_202611.zip`)

| tipo | ZIP | descomprimido | ficheros .atom | entries | ids únicos | CV `jerarquia` | CV solo `cp` |
|---|---|---|---|---|---|---|---|
| licitaciones | 192 MB | 1,84 GB | 122 | 60 554 | 39 375 | 4 437 | 327 |
| menores | 28 MB | 486 MB | 98 | 48 603 | 48 235 | 9 537 | 137 |
| agregadas | 14 MB | 275 MB | 52 | 24 245 | 15 398 | 0 | 0 |

(recuentos de CV sobre ids únicos; en entries: licitaciones 6 689 + 538, menores 9 558 + 141.)

- **Agregadas no tiene nada de la CV**: las plataformas agregadas son Cataluña, País Vasco, Andalucía, Madrid, Galicia, Navarra y La Rioja. La Generalitat y los entes locales valencianos publican directamente en PLACSP (feeds `licitaciones` y `menores`). Se mantiene el soporte por completitud.
- Parseo: ~28 s/mes para licitaciones y ~13 s/mes para menores con lxml `iterparse` (memoria constante).
- Estimación serie 2019–2026: ~90 ZIP mensuales por tipo; licitaciones ~150–200 MB/mes comprimido (≈15–20 GB en total), menores ~30 MB/mes. Descarga lenta (~130 KB/s observado: el ZIP de 192 MB tardó ~25 min; la serie completa de licitaciones llevaría >1 día a esa velocidad).

Completitud de campos en registros CV únicos de la muestra:

| campo | licitaciones (4 764) | menores (9 684) |
|---|---|---|
| CPV | 99,6 % | 79 % |
| presupuesto sin IVA | 100 % | 100 % |
| valor estimado | 100 % | 52 % |
| tramitación | 100 % | 64 % |
| fecha fin ofertas | 93 % | 22 % |
| importe adjudicación / adjudicatario | 53 % (el resto aún no adjudicado) | 99,9 % |
| **nº ofertas** | 56 % (todas las adjudicadas) | 100 % (93 % = 1 oferta) |
| **NIF adjudicatario** | 100 % de los adjudicatarios (5 % con scheme `OTROS`) | 100 % (20 % `OTROS`; ≥1 % anonimizado tipo `***1038**`) |
| fecha formalización | 37 % | 4 % |
| lotes | 23 % | <0,1 % |
| modificaciones | 3,6 % | 0 % |

Distribución CV licitaciones: procedimiento Abierto 2 006, Abierto simplificado 1 952, Restringido 529, **Negociado sin publicidad 176**; tramitación Urgente 113, **Emergencia 32**.

## 6. Licencia / condiciones

Datos abiertos del Ministerio de Hacienda (Dirección General del Patrimonio del Estado) sujetos a la Ley 37/2007 de reutilización de la información del sector público y RD 1495/2011: reutilización libre (también comercial) con las condiciones generales — citar la fuente ("Plataforma de Contratación del Sector Público, Ministerio de Hacienda"), indicar fecha de última actualización, no desnaturalizar la información ni sugerir patrocinio. Los datos personales (adjudicatarios persona física) vienen anonimizados parcialmente; respetar RGPD al publicarlos. *(Pendiente confirmar el texto exacto del aviso legal: la página de hacienda.gob.es no fue accesible desde el entorno.)*

## 7. Problemas detectados

- **Errores "200 OK"**: un fichero inexistente devuelve HTTP 200 (reason "Error") con HTML ("Su certificado no está autorizado…"). `download_zip` valida que sea ZIP y borra/lanza `FileNotFoundError`.
- **HEAD no funciona** (el servidor cierra la conexión) y no se envía `Content-Length`: no se puede conocer el tamaño antes de descargar.
- **TLS**: la cadena es FNMT (AC RAIZ FNMT-RCM SERVIDORES SEGUROS). `curl` con el almacén de macOS falla; `httpx`/certifi funciona.
- **Duplicados por versión** (ver §2) y ZIPs mensuales que incluyen actualizaciones de expedientes antiguos.
- **Presupuestos de lote**: en algunos expedientes todos los lotes repiten el presupuesto total (p. ej. 21076980: 3 lotes × 3 970 €). No sumar presupuestos de lote sin validar.
- **Lotes desiertos** con `ReceivedTenderQuantity=0`: se excluyen de `n_ofertas_min/max`.
- **NIF**: a veces en minúsculas, con prefijo `ES`, bajo `schemeName="OTROS"` (contiene NIF válidos, extranjeros y anonimizados); usar `nif_norm`.
- **Fechas de publicación**: en negociados sin publicidad no hay DOC_CN; `fecha_publicacion` cae en el primer aviso disponible (puede ser posterior a la adjudicación).
- **NUTS de ejecución** poco fiable (genérico `ES`/`ES52` en ~4 % de menores CV; describe el contrato, no el órgano).
- **Menores**: `estado` siempre RES; `tramitacion` falta en un 36 %; casi nunca fecha de formalización.
- Nombres de órganos y de consellerias cambian entre legislaturas: para series temporales agrupar por `nif`/`id_plataforma` del órgano, no por nombre. Muchos órganos GVA comparten NIF `S4611001A` (Generalitat): usar `id_plataforma` como identificador del órgano de contratación.
