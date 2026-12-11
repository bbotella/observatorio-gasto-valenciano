---
title: Metodología y fuentes
---

# Metodología y fuentes

## Qué es y qué no es un indicador de riesgo

Los indicadores de esta web son **señales estadísticas o formales** inspiradas en la literatura
internacional sobre riesgos en la contratación pública (OCDE, Comisión Europea/OLAF, Government
Transparency Institute). Sirven para **priorizar qué revisar**, no para afirmar que haya habido una
irregularidad: muchas alertas tienen una explicación legítima que solo se conoce leyendo el expediente.

- Cada alerta enlaza al registro oficial (PLACSP o BDNS) y cita la norma en que se basa.
- Las puntuaciones suman pesos fijos por indicador; no son probabilidades.
- Las tasas por órgano solo se muestran con al menos 10 contratos.
- Los cruces con el Registro Mercantil (BORME) son **por denominación**, porque el BORME no publica
  el NIF: son coincidencias a revisar y se descartan los nombres que corresponden a más de una empresa.

## Periodos

| Periodo | Fechas | Uso |
|---|---|---|
| Línea base | 1-1-2019 → 30-6-2023 | Referencia para comparar |
| Estudio | desde 1-7-2023 | Gobierno de la Generalitat surgido de las elecciones del 28-5-2023 |

En presupuestos locales, 2023 se trata como año de **transición** (presupuesto aprobado por la
corporación anterior y ejecutado por la nueva tras las elecciones municipales de mayo de 2023).

## Indicadores

```js
const defs = FileAttachment("data/indicadores.parquet").parquet();
const NORMAS = {
  "BOE-A-2017-12902": "Ley 9/2017, de Contratos del Sector Público",
  "BOE-A-2003-20977": "Ley 38/2003, General de Subvenciones",
  "BOE-A-2006-13371": "RD 887/2006, Reglamento de la Ley General de Subvenciones",
  "BOE-A-2004-4214": "RDL 2/2004, Texto refundido de la Ley Reguladora de las Haciendas Locales"
};
```

```js
display(Inputs.table(defs, {
  columns: ["descripcion", "norma", "articulo", "peso"],
  header: {descripcion: "Indicador", norma: "Norma", articulo: "Artículo", peso: "Peso"},
  format: {
    norma: (d) => htl.html`<a href="https://www.boe.es/buscar/act.php?id=${d}" target=_blank rel=noopener>${NORMAS[d] ?? d}</a>`,
    peso: (d) => d.toFixed(1)
  },
  width: {descripcion: 480, norma: 300, articulo: 100, peso: 60},
  rows: 30, select: false
}));
```

### Depuración de los indicadores: revisiones manuales

Cada indicador de contratos y subvenciones se ha revisado sobre una **muestra estratificada de
45 alertas** leídas una a una en la fuente (cinco revisiones, 1.000 casos en total; el detalle está en
`docs/analisis/revision_*.md` del repositorio). De cada revisión se aplican solo las **reglas básicas**:
las que quitan artefactos de datos y casos legítimos sin perder ninguna señal plausible de la muestra.
Las reglas opcionales no excluyen alertas; algunas se han convertido en **subindicadores** con su propio
peso y otras aparecen como **matiz** («A tener en cuenta») junto a la alerta: modificación prevista en el pliego,
emergencia, precios unitarios, falta de datos de ofertas, exclusividad técnica alegada, prórroga o licitación con
varias ofertas tramitada como emergencia.

| Indicador | Qué se depura | Por qué |
|---|---|---|
| Una sola oferta | Contratos basados en acuerdos marco, licitaciones al alza (bares, cánones, patrimoniales), prórrogas publicadas como licitación nueva y medicamentos por principio activo. La oferta única en un sistema dinámico de adquisición va aparte, con peso 0,5. | En un contrato basado o en una prórroga solo puede ofertar una empresa. |
| Negociado sin publicidad | Emergencias (ya tienen su indicador), basados en acuerdos marco, exclusividad artística o técnica, licencias y medicamentos, y negociados tras una licitación desierta del mismo órgano (art. 168.a). | El 92 % de las alertas eran excepciones legales. |
| Emergencia | Las de la DANA en sus primeros 6 meses, las de la COVID-19 y los contratos menores que no mencionan ninguna emergencia. Se añaden **emergencia impropia** (servicios ordinarios por emergencia mientras se licita, concesiones caducadas, transporte, campañas; peso 1,0) y **DANA tardía** (más de 180 días después; peso 0,8). | La tramitación de emergencia casi siempre es real; la señal está en el uso impropio. |
| Plazo corto | Se mide desde el **primer anuncio de licitación** de todas las versiones, con los mínimos de la LCSP por tipo (26 días en obras y concesiones, 30 en armonizados, 5 o 10 días hábiles en el sumario —sin sábados, domingos ni festivos de la Comunitat Valenciana—, la mitad si es urgente o con fondos PRTR). Se excluyen basados, préstamos, inmuebles y patrimoniales. Faltar un solo día pesa 0,4. | La fecha de la última versión ocultaba y fabricaba alertas, y el mínimo de 10 días era demasiado estricto para suministros y demasiado laxo para obras. |
| Menores (cerca, supera, fraccionamiento) | Umbral del TRLCSP antes del 9-3-2018 y de **50.000 € para universidades, centros de investigación y del Sistema Nacional de Salud** desde el 9-2-2019 (DA 54.ª LCSP), sin emergencias, errores de magnitud (×10 el umbral) ni IVA incluido por error. El fraccionamiento tiene una fila por contrato, sin republicaciones, y un subindicador **concentrado** (el umbral se alcanza en 30 días, con dos contratos al 80 % del umbral o con objetos parecidos). | Una cuarta parte del fraccionamiento y la mitad de los «supera» eran DA 54.ª; un tercio, objetos distintos al mismo proveedor. |
| Modificaciones | Se excluyen las prórrogas y las revisiones de precios, se quitan los registros repetidos y el porcentaje se calcula sobre el importe adjudicado; en los contratos con varios lotes, sobre el **lote** más modificado (cada registro se asigna a su lote por el número de contrato o encadenando importes). Las prórrogas tienen indicador propio: **prórroga excesiva** (peso 0,4), servicios y suministros que con las prórrogas superan los 5 años y 9 meses del art. 29.4, según al menos dos de tres estimaciones de la duración (las duraciones de PLACSP traen muchos errores de unidad). | Tres de cada cuatro alertas eran prórrogas (art. 29), no modificados (art. 205). |
| Empresa reciente | NIF que ya contrataba antes, de otra época por su numeración o que no casa con la forma jurídica; compraventas y concesiones. Peso 0,3; las adjudicaciones sin concurrencia de 15.000 € o más tienen indicador propio (0,5). | El 70 % eran menores de pocos cientos de euros. |
| Oferta sin baja | Precio fijado, basados, ofertas más bajas registradas y adjudicación por mejoras. Peso 0,2; los patrones «demás ofertas por encima» y «única oferta admitida» tienen indicador propio (0,6). | El precio lo fijaba la Administración en la mayoría de los casos. |
| Subvenciones | Personas físicas, entes públicos (ayuntamientos, universidades), nominativas (también las que lo dicen en las bases o tienen la ley de presupuestos como bases), previstas en una ley, préstamos y garantías, líneas regladas (50 o más beneficiarios) y pagos de contratos registrados como subvención. La recurrencia se cuenta por año natural. El cruce con los contratos exige el mismo organismo de la Generalitat (el cruce entre organismos distintos, con importes de 500.000 € o más, pesa 0,2). | Casi ninguna alerta era por sí sola un indicio: dos tercios eran personas físicas o entes públicos. |

**Correcciones del almacén** que afectan a todo el portal (diciembre de 2026):

- Los contratos menores publicados hasta octubre de 2021 y otras 28.000 licitaciones no traían el
  identificador del órgano: se rellena con el del mismo órgano en otras entradas (por DIR3 y nombre). Antes,
  115.145 contratos formaban un único «órgano» sin nombre en las tasas por órgano y fabricaban 11.000 alertas
  de fraccionamiento.
- 104.000 contratos de ayuntamientos y universidades figuraban como órganos estatales: se reasignan.
- 18.800 contratos (1.794 M€) de empresas, fundaciones y consorcios municipales o provinciales (EMT de València, aguas municipales, patronatos, consorcios de bomberos…) figuraban como Generalitat: se asignan a su ayuntamiento o diputación.
- Se conserva el **sistema de contratación** (acuerdo marco, sistema dinámico): las tasas de oferta única
  por órgano y las comparaciones entre periodos excluyen los contratos basados.
- Las modificaciones sin registros repetidos (el 13 %), con las prórrogas marcadas; un adjudicatario por
  contrato y NIF; y el importe de las entradas que agrupan contratos distintos sin lotes se suma.

### Calidad de los datos

Algunos registros de PLACSP tienen errores evidentes que los indicadores descartan en lugar de
convertirlos en alertas: contratos menores de más de 10 veces el umbral legal (casi siempre un cero
de más o el importe de un acuerdo marco), adjudicaciones de 9,5 o más veces el presupuesto, fechas
imposibles en origen (años como «0024» o «2035», que se corrigen o se anulan), plazos de ofertas que
terminan antes del anuncio y formalizaciones anteriores a la adjudicación. Se listan aquí para que
puedan comprobarse en la fuente.

```js
const calidad = FileAttachment("data/calidad_datos.parquet").parquet();
```

```js
const calidadFilas = Array.from(calidad, (d) => ({...d, importe: d.importe == null ? null : Number(d.importe)}));
const tiposCalidad = d3.rollups(calidadFilas, (v) => v.length, (d) => d.tipo).sort((a, b) => b[1] - a[1]);
const tipoCalidad = view(Inputs.select(["Todos", ...tiposCalidad.map(([t, n]) => t)], {label: "Tipo de error", format: (t) => t === "Todos" ? `Todos (${calidadFilas.length.toLocaleString("es-ES")})` : `${t} (${(tiposCalidad.find((x) => x[0] === t)?.[1] ?? 0).toLocaleString("es-ES")})`}));
```

```js
const busquedaCalidad = view(Inputs.search(calidadFilas.filter((d) => tipoCalidad === "Todos" || d.tipo === tipoCalidad), {placeholder: "Buscar órgano u objeto…", columns: ["organo", "objeto", "detalle"], format: (n) => `${n.toLocaleString("es-ES")} registros`}));
```

```js
display(Inputs.table(busquedaCalidad, {
  columns: ["tipo", "fecha", "organo", "objeto", "importe", "detalle", "link"],
  header: {tipo: "Error", fecha: "Fecha", organo: "Órgano", objeto: "Objeto", importe: "Adjudicado (sin IVA)", detalle: "Detalle", link: "Fuente"},
  format: {
    fecha: (d) => d == null ? "—" : new Date(d).toLocaleDateString("es-ES"),
    importe: (d) => d == null ? "—" : d.toLocaleString("es-ES", {maximumFractionDigits: 0}) + " €",
    link: (d) => d ? htl.html`<a href="${d}" target=_blank rel=noopener>PLACSP</a>` : "—"
  },
  width: {tipo: 200, fecha: 90, organo: 220, objeto: 320, importe: 120, detalle: 260, link: 70},
  rows: 15, select: false
}));
```

Los indicadores presupuestarios comparan cada ayuntamiento con los de su mismo tramo de población
en el mismo año, y marcan los valores en el **percentil 95** o superior.

**Control de la DANA.** Desde 2024, los municipios afectados por la DANA de octubre de 2024 se excluyen
del grupo de comparación y sus alertas se muestran aparte, con contexto "DANA": la reconstrucción dispara
el gasto y no debe confundirse con una anomalía. Se usa el listado oficial de la Generalitat (Decreto 164/2024
y ampliaciones, publicado por el Institut Cartogràfic Valencià): 103 municipios, todos de la provincia de Valencia.

## ¿Funcionan los indicadores? Validación con la Sindicatura

Se han hecho dos comprobaciones con los datos de la Sindicatura de Comptes.

**1. Contrato a contrato** (informes de fiscalización de 2020 a 2026: 340 contratos revisados por la Sindicatura y emparejados con PLACSP).
Las alertas concretas del observatorio coinciden con las irregularidades del mismo tipo que encontró la Sindicatura:

```js
const valCat = FileAttachment("data/validacion_contratos_categorias.parquet").parquet();
```

```js
{
  const NOM = {fraccionamiento: "Fraccionamiento", menor_cerca_umbral: "Menor cerca del umbral", menor_supera_umbral: "Menor que supera el umbral", negociado_sin_publicidad: "Negociado sin publicidad", emergencia: "Emergencia", oferta_unica: "Oferta única", modificacion_excesiva: "Modificación excesiva", plazo_corto: "Plazo corto",
    procedimiento_inadecuado: "Procedimiento inadecuado", emergencia_injustificada: "Emergencia injustificada", concurrencia: "Falta de concurrencia", modificaciones_prorrogas: "Modificados y prórrogas", plazos: "Plazos", criterios_adjudicacion: "Criterios de adjudicación"};
  const filas = Array.from(valCat, (d) => ({...d, alerta: NOM[d.alerta] ?? d.alerta, categoria: NOM[d.categoria_sindicatura] ?? d.categoria_sindicatura}));
  display(Inputs.table(filas, {
    columns: ["alerta", "categoria", "n_categoria", "n_ambas", "odds_ratio", "p_fisher"],
    header: {alerta: "Alerta del observatorio", categoria: "Incidencia de la Sindicatura", n_categoria: "Contratos con esa incidencia", n_ambas: "…que también tienen la alerta", odds_ratio: "Odds ratio", p_fisher: "p"},
    format: {odds_ratio: (d) => Number.isFinite(d) ? d.toFixed(1).replace(".", ",") : "—", p_fisher: (d) => d < 0.001 ? "< 0,001" : d.toFixed(3).replace(".", ",")},
    sort: "p_fisher", select: false, rows: 12
  }));
}
```

Destacan el fraccionamiento (la alerta de menor cerca del umbral multiplica por 6,8 las probabilidades de que la Sindicatura vea fraccionamiento),
las emergencias injustificadas (5 de 6 tenían la alerta de emergencia), los plazos y la oferta única (78 % de contratos con incidencias frente a 57 %).
La muestra de la Sindicatura no es aleatoria y los números son pequeños: son indicios de que las alertas apuntan bien, no una medida de su precisión.

**2. Ayuntamiento a ayuntamiento** (informes de control interno, 2021–2024). Las alertas **no** predicen qué ayuntamientos comunican omisiones
de fiscalización o acuerdos contra reparos mejor que el tamaño del ayuntamiento:

```js
const val = FileAttachment("data/validacion_prediccion.parquet").parquet();
```

```js
{
  const M = {solo_tamano: "Solo tamaño", tamano_e_indicadores: "Tamaño e indicadores", solo_indicadores: "Solo indicadores", "incidencia_año_anterior": "Incidencia el año anterior"};
  const filas = Array.from(val, (d) => ({...d}));
  const t = d3.rollups(filas, (v) => Object.fromEntries(v.map((d) => [d.etiqueta, d.auc_prueba])), (d) => d.modelo)
    .map(([m, v]) => ({modelo: M[m] ?? m, ofp: v.ofp, aco: v.aco}));
  display(Inputs.table(t, {
    header: {modelo: "Modelo", ofp: "AUC omisión de fiscalización", aco: "AUC acuerdos contra reparos"},
    format: {ofp: (d) => d.toFixed(2).replace(".", ","), aco: (d) => d.toFixed(2).replace(".", ",")},
    select: false, rows: 5
  }));
}
```

AUC de 0,5 = azar; 1 = acierto perfecto. **Conclusión:** las alertas son útiles como **señales para revisar contratos concretos**,
no como una nota de la gestión de un ayuntamiento; por eso el portal las muestra contrato a contrato y compara siempre entre
ayuntamientos del mismo tramo de población.

## Fuentes

| Fuente | Contenido | Reutilización |
|---|---|---|
| [Plataforma de Contratación del Sector Público](https://contrataciondelsectorpublico.gob.es/) | Licitaciones, adjudicaciones y contratos menores de todas las administraciones (2019–) | Ley 37/2007 y RD 1495/2011, con cita de la fuente |
| [TED — Diario Oficial de la UE](https://ted.europa.eu/) | Anuncios de contratos por encima de los umbrales europeos | Reutilización libre (Decisión 2011/833/UE) |
| [Dades obertes GVA](https://dadesobertes.gva.es/) | Registro Oficial de Contratos, ayudas concedidas (con importe pagado), grupos de interés (REGIA), ejecución presupuestaria, registros de fundaciones, asociaciones y cooperativas | CC BY 4.0 |
| [Base de Datos Nacional de Subvenciones](https://www.infosubvenciones.es/) | Convocatorias y concesiones (últimos 4 años) | Aviso legal del SNPSAP |
| [Ministerio de Hacienda — CONPREL](https://serviciostelematicosext.hacienda.gob.es/SGFAL/CONPREL) | Presupuestos y liquidaciones de las entidades locales | Ley 37/2007 |
| [Sindicatura de Comptes](https://www.sindicom.gva.es/) | Informes de control interno de entidades locales y de fiscalización de la contratación | Documentos públicos, con cita |
| [BOE — BORME](https://www.boe.es/diario_borme/) | Actos inscritos en el Registro Mercantil (Alicante, Castellón, Valencia) | Condiciones de reutilización del BOE |
| [BOE](https://www.boe.es/datosabiertos/) y [DOGV](https://dogv.gva.es/) | Normas consolidadas, decretos de ayudas, nombramientos y ceses de altos cargos, leyes de presupuestos | Condiciones de reutilización del BOE y del DOGV |
| [Institut Cartogràfic Valencià](https://icv.gva.es/) | Partido gobernante municipal, municipios afectados por la DANA | CC BY 4.0 |
| [Ministerio del Interior](https://infoelectoral.interior.gob.es/) | Resultados de las elecciones municipales | Ley 37/2007 |
| [INE](https://www.ine.es/) | Padrón municipal | Ley 37/2007 |

## Limitaciones conocidas

- **Contratos.** La fecha de publicación es la del primer anuncio de licitación entre todas las versiones
  de la entrada; 29.223 licitaciones no tienen anuncio de licitación y no se evalúa su plazo. En los
  contratos armonizados el plazo se cuenta desde el envío al DOUE, que no publica PLACSP: se mide desde la
  publicación en el perfil con 5 días de margen. Algunos lotes repiten el presupuesto total del expediente,
  y algunos importes adjudicados son el presupuesto y no la oferta. Las reglas de texto de las revisiones
  fallan cuando el objeto no nombra la causa (una DANA sin la palabra «DANA»). Los días hábiles descuentan los festivos
  nacionales, Viernes Santo, Lunes de Pascua, 19 de marzo, 24 de junio y 9 de octubre de todos los años: no se han
  contrastado con cada calendario laboral, no incluyen los traslados ni los festivos locales, y el 19 de marzo y el
  24 de junio no fueron festivos todos los años.
- **Subvenciones.** La BDNS no distingue explícitamente las subvenciones nominativas; se detectan por el
  texto (tipo, título, descripción y bases reguladoras). En la Generalitat, «beneficiario también
  contratista» exige que la subvención y el contrato sean del **mismo organismo**: la misma entidad (FGV,
  IVACE, Labora, Turisme…) o la misma área de gobierno (educación, sanidad, agricultura…), emparejando por
  nombre los concedentes de la BDNS con los órganos de contratación. Como las consellerias cambian de nombre
  en cada legislatura, dos consellerias que comparten un área cuentan como el mismo organismo. El cruce entre
  organismos distintos solo se señala con importes grandes (500.000 € o más en la subvención y en los
  contratos) y con peso 0,2. 13 concesiones (130 M€) que son pagos de
  contratos registrados como subvención no se suman como subvenciones. Desde finales de 2024 hay programas masivos con decenas de miles de concesiones (ayudas por la
  DANA de octubre de 2024, ayudas agrarias anuales, Bono Viaje, Bono Alquiler Joven…). Las
  convocatorias con 1.000 o más concesiones se marcan como **programa masivo** y se excluyen de los
  indicadores de concesión directa, porque son líneas regladas y no decisiones individuales; las
  ayudas de la DANA se identifican aparte para analizarlas por separado.
- **Presupuestos.** Hacienda publica las liquidaciones con uno o dos años de retraso y no incluye
  consorcios ni sociedades mercantiles.
- **BORME.** Solo se cubren las empresas inscritas en los registros de la Comunitat desde 2019: alrededor
  del 40 % de las sociedades adjudicatarias se encuentran en él.
- **Registro Oficial de Contratos de la Generalitat.** Desde 2024 los contratos basados en acuerdos marco
  se registran uno a uno, y el número de contratos menores de menos de 5.000 € registrados cae a menos de
  la mitad; las comparaciones excluyen los contratos derivados de acuerdos marco. La reestructuración de
  consellerias de 2023 impide comparar algunos órganos entre periodos.
- **Normativa excepcional.** El Decreto-ley 11/2024 declara de emergencia las actuaciones derivadas de la
  DANA, permite sustituir la fiscalización previa por control financiero posterior y exime a los
  beneficiarios de ayudas de estar al corriente de obligaciones tributarias. Las alertas de emergencia
  posteriores a octubre de 2024 tienen por tanto cobertura legal, aunque la relajación de controles es en sí
  un factor de riesgo que se documenta como contexto.
