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
- Las puntuaciones suman pesos fijos por indicador, calibrados con la precisión medida en revisiones
  manuales de muestras ([Pesos de los indicadores](#pesos-de-los-indicadores)); no son probabilidades.
- Las tasas por órgano solo se muestran con al menos 10 contratos.
- Los cruces con el Registro Mercantil (BORME) son **por denominación**, porque el BORME no publica
  el NIF: son coincidencias a revisar y se descartan los nombres que corresponden a más de una empresa.

<details>
<summary><strong>Glosario</strong>: siglas y términos técnicos que aparecen en esta página</summary>

**Fuentes y normas**

- **PLACSP**: Plataforma de Contratación del Sector Público, donde las administraciones publican sus licitaciones y contratos.
- **REGCON**: Registro Oficial de Contratos de la Generalitat.
- **BDNS**: Base de Datos Nacional de Subvenciones.
- **TED / DOUE**: versión digital del Diario Oficial de la Unión Europea, donde se anuncian los contratos que superan los umbrales europeos.
- **BORME**: Boletín Oficial del Registro Mercantil (constitución de empresas, nombramientos de administradores…).
- **LCSP**: Ley 9/2017, de Contratos del Sector Público. **TRLCSP**: el texto refundido anterior, vigente hasta el 9-3-2018.
- **DA 54.ª**: disposición adicional 54.ª de la LCSP, que eleva a 50.000 € el límite del contrato menor en universidades, centros de investigación y sanidad.
- **DIR3**: código oficial que identifica a cada órgano de la administración.
- **IGG**: Intervención General de la Generalitat. **CEE**: centros especiales de empleo. **AIE**: agrupación de interés económico.
- **PRTR**: Plan de Recuperación, Transformación y Resiliencia (fondos europeos Next Generation).

**Contratación**

- **Contrato menor**: contrato de poco importe (hasta 15.000 € en servicios y suministros y 40.000 € en obras) que se adjudica sin licitación.
- **Negociado sin publicidad**: procedimiento en que el órgano negocia con una o varias empresas sin anuncio público; la ley lo limita a casos tasados.
- **Acuerdo marco** y **contrato basado**: el acuerdo marco selecciona antes a unas empresas; después se les encargan contratos «basados» en él.
- **SDA**: sistema dinámico de adquisición, una lista abierta de proveedores para compras habituales.
- **Armonizado (SARA)**: contrato que supera los umbrales europeos y debe anunciarse en el DOUE.

**Estadística**

- **Muestra estratificada**: muestra que toma casos de todos los grupos (tipos de contrato, administraciones, importes) y no solo de los más numerosos.
- **Precisión**: proporción de alertas revisadas a mano que resultan ser una señal plausible de irregularidad.
- **Peso** y **puntuación**: cada indicador tiene un peso entre 0 y 1 según su precisión; la puntuación de un contrato suma los pesos de sus alertas.
- **Subindicador**: variante más estrecha de un indicador (por ejemplo, «emergencia impropia» dentro de «emergencia»); suma su peso al del indicador principal.
- **Matiz** («A tener en cuenta»): circunstancia que suele explicar una alerta sin anularla; se muestra junto a ella.
- **Informativo**: indicador con peso 0; se muestra, pero no suma a la puntuación.
- **Logit / log-odds**: transformación matemática de una proporción que permite comparar precisiones en una escala continua.
- **Prior Beta(1,1)** y **encoger hacia el 50 %**: corrección que evita que muestras muy pequeñas den precisiones extremas (0 % o 100 %).
- **Intervalo de confianza (IC 95 %)**: margen de valores compatibles con los datos; cuanto más ancho, más incertidumbre.
- **p** (o **valor p**): probabilidad de obtener un resultado así por puro azar. Por debajo de 0,05 se suele considerar significativo.
- **Odds ratio**: cuántas veces más probable es una incidencia cuando hay alerta que cuando no la hay (1 = sin relación). **Prueba de Fisher**: prueba estadística para tablas pequeñas.
- **AUC**: capacidad de una puntuación para ordenar bien los casos; 0,5 equivale al azar y 1, a un acierto perfecto.
- **Kappa**: grado de acuerdo entre dos revisores, descontando el que se daría por azar (1 = acuerdo total).
- **Regresión logística (L2)** y **validación cruzada**: modelo estadístico que estima pesos a partir de los datos, y forma de medirlo con casos que no ha visto.
- **N-gramas TF-IDF**: técnica para comparar textos por fragmentos de letras, tolerante a plurales, variantes y castellano o valenciano.
- **Noisy-OR**: otra forma de combinar varias alertas en una sola probabilidad.
- **Reglas C4, E4…**: códigos internos de las reglas de las revisiones manuales, documentadas en el repositorio.

</details>

## Periodos

| Periodo | Fechas | Uso |
|---|---|---|
| Línea base | 1-1-2019 → 30-6-2023 | Referencia para comparar |
| Estudio | desde 1-7-2023 | Gobierno de la Generalitat surgido de las elecciones del 28-5-2023 |

En presupuestos locales, 2023 se trata como año de **transición** (presupuesto aprobado por la
corporación anterior y ejecutado por la nueva tras las elecciones municipales de mayo de 2023).

## Indicadores

Cada indicador, la norma en que se basa y su **peso** en la puntuación (de 0 a 1; ver [Pesos de los indicadores](#pesos-de-los-indicadores)):

```js
import {leerParquet} from "./components/parquet.js";
import {limpiaDescripcion} from "./components/fmt.js";
const defs = leerParquet(FileAttachment("data/indicadores.parquet"));
const NORMAS = {
  "BOE-A-2017-12902": "Ley 9/2017, de Contratos del Sector Público",
  "BOE-A-2003-20977": "Ley 38/2003, General de Subvenciones",
  "BOE-A-2006-13371": "RD 887/2006, Reglamento de la Ley General de Subvenciones",
  "BOE-A-2004-4214": "RDL 2/2004, Texto refundido de la Ley Reguladora de las Haciendas Locales"
};
```

```js
display(Inputs.table(defs, {
  columns: ["descripcion", "peso", "norma", "articulo"],
  header: {descripcion: "Indicador", norma: "Norma", articulo: "Artículo", peso: "Peso"},
  format: {
    descripcion: limpiaDescripcion,
    norma: (d) => htl.html`<a href="https://www.boe.es/buscar/act.php?id=${d}" target=_blank rel=noopener>${NORMAS[d] ?? d}</a>`,
    peso: (d) => d.toLocaleString("es-ES", {minimumFractionDigits: 2, maximumFractionDigits: 2})
  },
  width: {descripcion: 400, norma: 230, articulo: 110, peso: 60},
  rows: 30, select: false
}));
```

### Depuración de los indicadores: revisiones manuales

Cada indicador de contratos y subvenciones se ha revisado sobre una **muestra estratificada de
45 alertas** (con casos de todos los tipos, no solo de los más frecuentes) leídas una a una en la fuente ([cinco revisiones y 1.000 casos en total](https://github.com/bbotella/observatorio-gasto-valenciano/tree/main/docs/analisis)). De cada revisión se aplican solo las **reglas básicas**:
las que quitan artefactos de datos y casos legítimos sin perder ninguna señal plausible de la muestra.
Las reglas opcionales no excluyen alertas; algunas se han convertido en **subindicadores** (variantes más estrechas
de un indicador, con su propio peso) y otras aparecen como **matiz** («A tener en cuenta»: una circunstancia que suele
explicar la alerta) junto a ella: modificación prevista en el pliego,
emergencia, precios unitarios, falta de datos de ofertas, exclusividad técnica alegada, prórroga o licitación con
varias ofertas tramitada como emergencia. Desde diciembre de 2026 hay dos matices más en contratos:

- **menor aislado** (en 6.309 de los 21.422 menores cerca del umbral): el adjudicatario no suma el umbral con
  otros menores del mismo órgano en ±12 meses, ningún objeto parecido lo suma, el objeto no es un tramo de un
  servicio continuo y no hay menores parecidos de otras empresas que sumen su importe (reparto). Un importe junto
  al umbral es legal; lo que sugiere fraccionamiento es la compañía;
- **vinculadas no concentradas** (303 de 485): las compras al grupo de empresas no se concentran (ni en 30 días, ni
  dos cerca del umbral, ni objetos parecidos) y pueden ser objetos distintos o necesidades recurrentes.

Las subvenciones también llevan matices: una convocatoria de 20 a 49 beneficiarios, que puede ser una línea reglada;
recurrencia con menos de tres convocatorias distintas en el año, que suele indicar pagos parciales de un mismo
convenio; y empresa o entidad nueva con una ayuda directa pequeña o una entidad que la obtuvo en concurrencia.

La **empresa beneficiaria de menos de un año** solo cuenta desde diciembre de 2026 en concesiones directas o en
concurrencia de 500.000 € o más (regla E4 de la revisión). En la muestra de la reevaluación, las 24 concesiones en
concurrencia por menos de ese importe eran ayudas normales a empresas nuevas (artes escénicas, comercio, valenciano)
y las cuatro señales (11 M€ por decreto a una empresa de cinco meses, dos proyectos industriales estratégicos de más
de un millón y una AIE con convenio) quedan dentro. Las alertas bajan de 216 a 21 y la precisión de la muestra sube
del 5 % al 49 %; el peso pasa de 0,1 a 0,5 (la fórmula da 0,7, pero la muestra que queda es de siete casos). Las
concesiones con alertas a personas jurídicas se listan en [Subvenciones](./subvenciones#concesiones-con-alertas).

| Indicador | Qué se depura | Por qué |
|---|---|---|
| Una sola oferta | Contratos basados en acuerdos marco, licitaciones al alza (bares, cánones, patrimoniales), prórrogas publicadas como licitación nueva y medicamentos por principio activo. La oferta única en un sistema dinámico de adquisición va aparte. | En un contrato basado o en una prórroga solo puede ofertar una empresa. |
| Negociado sin publicidad | Emergencias (ya tienen su indicador), basados en acuerdos marco, exclusividad artística o técnica, licencias y medicamentos, y negociados tras una licitación desierta del mismo órgano (art. 168.a). | El 92 % de las alertas eran excepciones legales. |
| Emergencia | Las de la DANA en sus primeros 6 meses, las de la COVID-19 y los contratos menores que no mencionan ninguna emergencia. Se añaden **emergencia impropia** (servicios ordinarios por emergencia mientras se licita, concesiones caducadas, transporte, campañas; sin las averías ni la COVID) y **DANA tardía** (más de 180 días después, cuando el texto o el REGCON nombran la DANA: no basta con que el municipio esté afectado, ni cuenta otra DANA posterior). | La tramitación de emergencia casi siempre es real; la señal está en el uso impropio. |
| Plazo corto | Se mide desde el **primer anuncio de licitación** de todas las versiones, con los mínimos de la LCSP por tipo (26 días en obras y concesiones, 30 en armonizados, 5 o 10 días hábiles en el sumario —sin sábados, domingos ni festivos de la Comunitat Valenciana—, la mitad si es urgente o con fondos PRTR). Se excluyen basados, préstamos, inmuebles, patrimoniales y Correos, Aena y los puertos por debajo de los umbrales de los sectores especiales. Se usa el fin de ofertas más tardío de todas las versiones y, si la marca de armonizado no casa con el valor estimado, el mínimo no armonizado. Faltar un solo día es un indicador aparte. | La fecha de la última versión ocultaba y fabricaba alertas, y el mínimo de 10 días era demasiado estricto para suministros y demasiado laxo para obras. |
| Menores (cerca, supera, fraccionamiento) | Umbral del TRLCSP antes del 9-3-2018 y de **50.000 € para universidades, centros de investigación y del Sistema Nacional de Salud** desde el 9-2-2019 (DA 54.ª LCSP), sin emergencias, errores de magnitud (×10 el umbral) ni IVA incluido por error. El fraccionamiento tiene una fila por contrato, sin republicaciones, y un subindicador **concentrado** (el umbral se alcanza en 30 días, con dos contratos al 80 % del umbral o con objetos parecidos). | Una cuarta parte del fraccionamiento y la mitad de los «supera» eran DA 54.ª; un tercio, objetos distintos al mismo proveedor. |
| Modificaciones | Se excluyen las prórrogas y las revisiones de precios, se quitan los registros repetidos y el porcentaje se calcula sobre el importe adjudicado; en los contratos con varios lotes, sobre el **lote** más modificado (cada registro se asigna a su lote por el número de contrato o encadenando importes). Las prórrogas tienen indicador propio: **prórroga excesiva**, servicios y suministros que con las prórrogas superan los 5 años y 9 meses del art. 29.4, según al menos dos de tres estimaciones de la duración (las duraciones de PLACSP traen muchos errores de unidad; las prórrogas se cuentan por lote, y no se evalúan los servicios ligados a una obra). | Tres de cada cuatro alertas eran prórrogas (art. 29), no modificados (art. 205). |
| Empresa reciente | NIF que ya contrataba antes, de otra época por su numeración o que no casa con la forma jurídica; compraventas y concesiones. Es informativo (peso 0); las adjudicaciones sin concurrencia de 15.000 € o más tienen indicador propio. | El 70 % eran menores de pocos cientos de euros. |
| Oferta sin baja | Precio fijado, basados, ofertas más bajas registradas, adjudicación por mejoras y ofertas en otras unidades (porcentajes, céntimos). Es informativo (peso 0); los patrones «demás ofertas por encima» (sin emergencias) y «única oferta admitida» (sin precios unitarios) tienen indicador propio. | El precio lo fijaba la Administración en la mayoría de los casos. |
| Subvenciones | Personas físicas, entes públicos (ayuntamientos, universidades), nominativas (también las que lo dicen en las bases o tienen la ley de presupuestos como bases), previstas en una ley, préstamos y garantías, líneas regladas (50 o más beneficiarios) y pagos de contratos registrados como subvención. La recurrencia se cuenta por año natural. El cruce con los contratos exige el mismo organismo de la Generalitat y contratos en los 3 años anteriores o posteriores a la concesión (el cruce entre organismos distintos exige 500.000 € o más en la subvención y en contratos que no sean basados en acuerdos marco, concesiones ni vehículos). Desde diciembre de 2026, también se excluyen los beneficiarios que son órganos de contratación en PLACSP (sector público con forma privada), las nominativas abreviadas, las directas «canónicas» con 10 o más beneficiarios (convocatorias públicas), los intermediarios de ayudas individuales (copago farmacéutico, becas de comedor) y, en la recurrencia, los grupos formados solo por nominativas. | Casi ninguna alerta era por sí sola un indicio: dos tercios eran personas físicas o entes públicos. |

**Correcciones del almacén** que afectan a todo el portal (diciembre de 2026):

- Los contratos menores publicados hasta octubre de 2021 y otras 28.000 licitaciones no traían el
  identificador del órgano: se rellena con el del mismo órgano en otras entradas (por DIR3 y nombre). Antes,
  115.145 contratos formaban un único «órgano» sin nombre en las tasas por órgano y fabricaban 11.000 alertas
  de fraccionamiento.
- 104.000 contratos de ayuntamientos y universidades figuraban como órganos estatales: se reasignan.
- 18.800 contratos (1.794 M€) de empresas, fundaciones y consorcios municipales o provinciales (EMT de València, aguas municipales, patronatos, consorcios de bomberos…) figuraban como Generalitat: se asignan a su ayuntamiento o diputación. De los 394 (12 M€) que quedaban sin municipio, 364 se asignan por exónimos (Calpe, San Juan de Alicante), el nombre del ente («Residencia de Mayores Rafelbunyol») o el [Inventario de Entes del Sector Público Local](https://serviciostelematicosext.hacienda.gob.es/sgcief/InventarioBDGEL) de Hacienda, que da el NIF de cada sociedad, fundación u organismo municipal y el del ayuntamiento del que depende. Los 30 restantes son consorcios supramunicipales. Con el inventario y los nombres de los órganos sin jerarquía («Junta de Gobierno del Ayuntamiento de Onda») se asignan además a su municipio unos 3.700 contratos locales más.
- **Mancomunidades, consorcios y otras entidades locales.** Antes, 9.700 contratos locales (296 M€) no tenían administración (ni ayuntamiento ni diputación). Ahora cada uno se asigna a su entidad con el NIF del inventario: la propia mancomunidad, entidad metropolitana o entidad local menor, o, para los consorcios y demás entes dependientes, la entidad de la que dependen (si es una diputación, la diputación). Son 78 entidades con 8.000 contratos (188 M€) y se listan en [Contratos](./contratos#mancomunidades-consorcios-y-otras-entidades-locales). Quedan 52 contratos sin órgano identificable. Las subvenciones que conceden estas entidades en la BDNS se les asignan por el nombre (1.407 concesiones), así que el cruce beneficiario–contratista de la misma administración también las cubre. El Consorcio Hospitalario Provincial de Castellón (815 contratos, 74 M€), que PLACSP cuelga de la Conselleria de Sanidad, pasa al sector autonómico.
- Las sociedades y fundaciones del inventario cuentan como **sector público** en las subvenciones aunque tengan forma privada (264 entes de las tres provincias; 960 concesiones, 235 M€).
- Se conserva el **sistema de contratación** (acuerdo marco, sistema dinámico): las tasas de oferta única
  por órgano y las comparaciones entre periodos excluyen los contratos basados.
- Las modificaciones sin registros repetidos (el 13 %), con las prórrogas marcadas; un adjudicatario por
  contrato y NIF; y el importe de las entradas que agrupan contratos distintos sin lotes se suma.
- Segunda revisión (reevaluación de diciembre de 2026): en los menores, las ofertas pedidas registradas como
  resultados ya no se suman como adjudicación; el plazo de ofertas usa el fin de ofertas más tardío de todas
  las versiones; las reducciones anotadas con signo positivo y los registros cuyo «importe de la modificación»
  es el total anterior se corrigen, y los registros que añaden duración por la parte proporcional del importe
  cuentan como prórrogas.

### Reevaluación y reglas adicionales (diciembre de 2026)

Tras aplicar las reglas básicas se volvió a medir la precisión de cada indicador sobre una nueva muestra
de [564 contratos](https://github.com/bbotella/observatorio-gasto-valenciano/blob/main/docs/analisis/reevaluacion_contratos.md) y [192 subvenciones](https://github.com/bbotella/observatorio-gasto-valenciano/blob/main/docs/analisis/reevaluacion_subvenciones.md). De ahí salen otras reglas que **no quitan
ninguna señal plausible de las muestras** y que ahora se aplican: prórrogas y servicios artísticos en el negociado,
DANA de órganos estatales, errores de magnitud y prórrogas en los menores, viajes en el fraccionamiento,
modificaciones del 50 % exacto o con registros incoherentes, basados y cánones en el adjudicado sobre el presupuesto,
emergencias y precios unitarios en la oferta sin baja… Dos umbrales de gravedad no quitan la alerta, la **matizan**:
un negociado o un plazo corto por importe de contrato menor (se podía adjudicar sin licitar) y la empresa nueva
con tres o más ofertas en un menor.

Dos indicadores nuevos de subvenciones salen de los informes de la Sindicatura:

- **Línea de concesión directa repetida** (informativo): un decreto de bases de concesión directa que repite una línea
  de un ejercicio anterior. La Sindicatura y la Intervención General piden convocar en concurrencia la línea de
  centros especiales de empleo de LABORA, que se concedía cada año por decreto. Una convocatoria cuenta como
  repetición solo si se parece directamente a un decreto de un año anterior del mismo órgano (sin cadenas entre
  objetos distintos). Revisadas 30 alertas, las 30 son señal, pero salen de 2 decretos de una sola línea y el
  indicador se diseñó con ese caso. Una segunda revisión a ciegas las considera legítimas: el Real Decreto 357/2006
  ampara la concesión directa a los centros especiales de empleo y la «concurrencia» de 2025 reparte con el mismo
  criterio. Queda como informativo.
- **Ayuntamientos sin concesiones en la BDNS** (tabla por entidad en la página de subvenciones): ayuntamientos que
  contratan y no registran ninguna concesión en algún año completo.

## Pesos de los indicadores

El peso de cada indicador mide cuánto aumenta una alerta la probabilidad de que haya una irregularidad, según la
**precisión** medida en la reevaluación (proporción de alertas de la muestra que son una señal plausible):

- **Contratos:** log-odds (una transformación matemática de la proporción; ver el glosario) de la precisión, ponderada por gravedad (la señal débil —compras recurrentes, un día de
  falta, oferta única en un SDA— cuenta la mitad) y encogida hacia el 50 % con medio caso de cada clase
  (p\* = (k + 0,5) / (n + 1)), reescalada para que un 10 % valga 0, un 50 % valga 0,5 y un 90 % valga 1:
  peso = (logit p\* − logit 0,10) / (logit 0,90 − logit 0,10), entre 0 y 1 y redondeado a 0,05. Hasta diciembre
  de 2026 sumaban 0,10 los que coincidían con las incidencias de la Sindicatura; la revisión independiente de los pesos
  comprobó que esas coincidencias ya no se sostienen (las emergencias coinciden hoy en 0 de 6) y el suplemento se quitó.
- **Subvenciones:** la misma idea con un prior Beta(1,1) (p̃ = (k + 1) / (n + 2)) y, desde diciembre de 2026, **la
  misma escala que los contratos**. Antes, el 5 % valía 0 y el 75 % valía 1, con un suelo de 0,1, así que un 25 % de
  precisión pesaba 0,5 en subvenciones y 0,25 en contratos. Los pesos se convirtieron conservando la precisión de la que
  salían: la directa no nominativa pasa de 0,5 a 0,3, la recurrente de 0,4 a 0,2, el contratista de 0,8 a 0,55 y la
  entidad nueva de 0,3 a 0,1.
- **Subindicadores:** sus alertas suman los dos pesos; el subindicador lleva solo el incremento sobre su padre (una
  emergencia impropia pesa 0,1 + 0,5 = 0,6).
- **Familia de los menores** (cerca del umbral, acompañado, reparto, fraccionamiento y concentrado): sus pesos se suman con un
  tope de 0,85. Un menor cerca del umbral que además tiene alerta de fraccionamiento tiene una precisión del 83 % (20
  de 24 en las muestras): por la fórmula, 0,82, no el 1,3 que daría la suma. Cuando un subindicador no añade precisión al padre, o el resto del
  padre no tiene señal en la muestra, pesa 0: la alerta se sigue mostrando como **informativa**.

Algunos pesos se corrigen sobre la fórmula: la empresa nueva sin concurrencia queda en 0,6 (su precisión del 100 %
es circular: el indicador se definió con el criterio de la revisión) y el contratista de subvenciones en 0,55 (el
límite inferior del intervalo de su precisión).

*La columna «ahora» recoge todas las alertas del almacén en la revisión del 13-12-2026, de cualquier fecha. Los recuentos de la página de indicadores cambian con cada actualización de datos y con los filtros de periodo y administración.*

| Indicador | Alertas antes → ahora | Precisión antes → ahora | Peso antes → ahora |
|---|---:|---|---|
| Una sola oferta | 18.533 → 18.532 | 80 % → 100 % | 1,0 → 1,0 |
| Una sola oferta en un SDA | 2.319 → 2.319 | 5 de 5 → 99 % | 0,5 → 0,5 |
| Negociado sin publicidad | 2.640 → 2.379 | 6 % → 23 % | 0,7 → 0,25 |
| Emergencia | 1.353 → 1.290 | 20 % → 34 % | 0,5 → 0,1 |
| Emergencia impropia (sobre emergencia) | 248 → 203 | 6 de 7 → 63 % | 1,0 → 0,5 |
| Emergencia DANA tardía (sobre emergencia) | 112 → 71 | 1 de 1 → 58 % | 0,8 → 0,45 |
| Plazo corto | 2.557 → 2.287 | 47 % → 69 % | 0,8 → 0,7 |
| Plazo corto por un día | 1.155 → 1.084 | — → 72 % | 0,4 → 0,4 |
| Menor cerca del umbral (aislado) | 21.429 → 21.422 | 65 % → 37 % (aislados, 13 de 30 revisados a fondo) | 0,3 → 0,4 |
| Menor cerca del umbral acompañado (sobre el anterior) | — → 11.073 | — → 96 % (14 de 15) | — → 0,35 |
| Menor cerca del umbral aislado con reparto entre empresas (sobre el anterior) | — → 3.577 | — → 65 % (11 de 17), no confirmado por la Sindicatura | — → 0 (informativo) |
| Menor por encima del umbral | 505 → 455 | 36 % → 71 % | 0,6 → 0,65 |
| Menor igual al umbral | 287 → 287 | 5 de 5 → 100 % (señal mínima) | 0,1 → 0,05 |
| Fraccionamiento | 59.760 → 58.393 | 32 % → 67 % | 0,5 → 0,55 |
| Fraccionamiento concentrado (sobre fraccionamiento) | 16.716 → 16.517 | 55 % (previsto) → 55 % | 0,5 → 0 (informativo) |
| Criterios de juicio de valor mayoritarios (art. 146.2 LCSP; desde 2022, cuando PLACSP informa el tipo de criterio) | — → 1.552 | 23 % (7 de 30) | — → 0 (informativo) |
| Juicio de valor mayoritario depurado (sin negociados sin publicidad, concursos de proyectos ni contratos patrimoniales, privados o especiales) | — → 1.045 | 20 % en una doble revisión ciega de 30 casos (acuerdo entre revisores, kappa, de 0,79 sobre 1; 41–47 % en revisiones previas de un solo revisor) | — → 0,15 |
| Fraccionamiento entre empresas vinculadas | — → 485 | 40 % → 58 % | — → 0,55 |
| Modificación excesiva | 111 → 96 | 6 % → 22 % | 0,8 → 0,2 |
| Prórroga excesiva | 5 → 3 | — → 2 de 5 | 0,4 → 0,4 |
| Empresa reciente | 3.855 → 3.855 | 13 % → 14 % | 0,3 → 0 (informativo) |
| Empresa reciente sin concurrencia | 905 → 905 | — → 100 % (circular) | 0,5 → 0,6 |
| Oferta sin baja | 2.308 → 1.858 | 5 % → 5 % (74 % indeterminado) | 0,2 → 0 (informativo) |
| Sin baja, demás ofertas por encima | 29 → 21 | — → 69 % | 0,6 → 0,7 |
| Sin baja, única oferta admitida | 58 → 50 | 2 de 2 → 72 % | 0,6 → 0,7 |
| Adjudicado sobre el presupuesto | 58 → 37 | 3 % → 31 % | 0,8 → 0,3 |
| Subvención directa no nominativa | 10.003 → 8.478 | 6 % → 25 % | 0,5 → 0,3 |
| Beneficiario recurrente (directas) | 1.496 → 997 | 0 de 45 → 22 % | 0,6 → 0,2 |
| Comunicación tardía a la BDNS (sobre la directa) | 1.423 → 1.230 | 0 de 45 → 33 % | 0,2 → 0,1 |
| Beneficiario también contratista | 1.536 → 1.282 | 24 % → 73 % | 0,4 → 0,55 |
| Contratista de otro organismo (sobre la directa) | 12 → 6 | — → 4 de 12 | 0,2 → 0,1 |
| Empresa beneficiaria de menos de un año | 216 → 21 | 0,1 % → 49 % | 0,3 → 0,5 |
| Entidad beneficiaria recién inscrita | 188 → 188 | 8 % → 14 % | 0,3 → 0,1 |
| Línea de concesión directa repetida | — → 727 | 30 de 30 para un revisor, 0 de 30 para otro (la concesión directa a los CEE la ampara el RD 357/2006) | — → 0 (informativo) |

«Antes» son las alertas y los pesos previos a la reevaluación, y la precisión de la primera revisión manual; «ahora»,
las alertas con las reglas adicionales y la precisión de la reevaluación, medida **antes** de aplicarlas: como no
quitan señales de la muestra, la precisión actual debería ser igual o mayor. La excepción es el contratista de
subvenciones: la ventana de 3 años quita 4 de sus 24 señales de la muestra (tres institutos tecnológicos del IVACE,
contratistas por un acuerdo marco de 2019, y una federación cultural con contratos de 2021) y 3 de sus 6 casos
indeterminados; en las alertas que quedan, la precisión de la muestra sube del 73 % al 84 %.

### Contratos fiscalizados y pesos publicados

La validación se recalcula en cada actualización. Solo entran contratos del cuadro de muestra de un informe que se pueden identificar de forma unívoca en PLACSP por expediente, ejercicio y órgano. La [tabla de equivalencias revisadas](https://github.com/bbotella/observatorio-gasto-valenciano/blob/main/data/semillas/sindicatura/organos.csv) recoge las denominaciones en castellano y valenciano. Dos páginas de un informe local y una del informe especial de la DANA se identifican mediante el [documento y la página](https://github.com/bbotella/observatorio-gasto-valenciano/blob/main/data/semillas/sindicatura/secciones.csv).

```js
import {evaluarPesos} from "./components/contraste.js";
import {varios} from "./components/archivos.js";
const modelosFiscalizacion = await varios("modelo_contratos_auc","modelo_contratos_etiquetas");
display(evaluarPesos(modelosFiscalizacion.modelo_contratos_auc, modelosFiscalizacion.modelo_contratos_etiquetas));
```

La revisión histórica de pesos usó un cruce más amplio por expediente y año. En esa versión podía entrar el contrato de mayor puntuación entre varios candidatos. Los resultados nuevos prescinden de esa selección. La [sección de contraste](./contraste) permite revisar la muestra que se utiliza ahora, incluidas las filas descartadas.

**Revisión independiente de los pesos (diciembre de 2026).** Una segunda revisión, hecha con otro modelo de IA sobre
[las mismas muestras](https://github.com/bbotella/observatorio-gasto-valenciano/blob/main/docs/analisis/revision_pesos_fable.md), recalculó los pesos y reprodujo los documentados. De ella
salen cuatro cambios:

- el menor cerca del umbral pesa 0,4 si está aislado y 0,75 si está acompañado. La revisión independiente propuso 0,1
  para los aislados (1 señal de 15), pero 14 de esos 15 se habían clasificado por una regla por defecto. Al revisar a
  fondo 30 aislados nuevos, 13 resultaron ser señal: troceos entre empresas distintas del mismo encargo, encadenamientos
  año a año, servicios continuos troceados. La precisión ponderada es del 37 % (IC 27–61 % sin ponderar). Ampliar la
  regla C4 a toda la administración y a 24 meses no los separa mejor (4 de 9 frente a 9 de 21). Lo que sí los separa es
  comparar el objeto por **fragmentos de caracteres** (n-gramas TF-IDF, que toleran plurales, flexiones y castellano o
  valenciano) con los menores de **otras empresas** en la misma administración y tipo en ±12 meses: si los parecidos
  suman al menos su importe, es un posible reparto (11 de 17 son señal; sin reparto, 2 de 13). Pero el umbral se eligió
  con esa misma muestra, y en los contratos de la Sindicatura va al revés: 0 de 7 aislados con reparto tienen una
  incidencia objetivo, frente a 4 de 4 sin él. Por eso el reparto se muestra como subindicador **informativo** y no
  cambia los pesos;
- la familia de los menores lleva un tope de 0,85;
- la oferta sin baja pasa a 0: su subida a 0,2 se apoyaba en una diferencia de AUC que es ruido, y además hacía que
  sus subindicadores sumaran 0,9 en vez de 0,7;
- se quita el suplemento de la Sindicatura.

Con todo ello, los contratos con puntuación de 1 o más bajan de unos 26.000 a 18.900, y el AUC frente a la Sindicatura
no cambia. Se probaron y descartaron otras formas de combinar las alertas (*noisy-OR* con la precisión como
probabilidad, máximo por familia, número de alertas): ninguna mejora la suma.

### Calidad de los datos

Algunos registros de PLACSP tienen errores evidentes que los indicadores descartan en lugar de
convertirlos en alertas: contratos menores de más de 10 veces el umbral legal (casi siempre un cero
de más o el importe de un acuerdo marco), adjudicaciones de 9,5 o más veces el presupuesto, fechas
imposibles en origen (años como «0024» o «2035», que se corrigen o se anulan), plazos de ofertas que
terminan antes del anuncio y formalizaciones anteriores a la adjudicación. Se listan aquí para que
puedan comprobarse en la fuente.

```js
const calidad = leerParquet(FileAttachment("data/calidad_datos.parquet"));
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
    importe: (d) => d == null ? "—" : d.toLocaleString("es-ES", {maximumFractionDigits: 0, useGrouping: "always"}) + " €",
    // Fechas ISO → d/m/aaaa y cifras con separador de miles
    detalle: (d) => (d ?? "").replace(/(\d{4})-(\d{2})-(\d{2})(?: \d{2}:\d{2}(?::\d{2})?)?/g, (m, a, me, di) => `${+di}/${+me}/${a}`)
      .replace(/\b\d{4,}\b(?= €)/g, (n) => Number(n).toLocaleString("es-ES", {useGrouping: "always"})),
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

```js
const resumenValidacion = await FileAttachment("data/resumen.json").json();
const muestraContratos = resumenValidacion.validacion_contratos;
const periodoFiscalizado = muestraContratos?.desde == null ? "" : muestraContratos.desde === muestraContratos.hasta
  ? ` del ejercicio ${muestraContratos.desde}` : ` de los ejercicios ${muestraContratos.desde}–${muestraContratos.hasta}`;
const valCat = leerParquet(FileAttachment("data/validacion_contratos_categorias.parquet"));
```

**1. Contrato a contrato.** Se comparan las alertas del observatorio con las incidencias del mismo tipo que encontró
la Sindicatura en los ${muestraContratos?.n ?? ""} contratos fiscalizados${periodoFiscalizado} emparejados con PLACSP.

```js
{
  const NOM = {fraccionamiento: "Fraccionamiento", menor_cerca_umbral: "Menor cerca del umbral", menor_supera_umbral: "Menor que supera el umbral", negociado_sin_publicidad: "Negociado sin publicidad", emergencia: "Emergencia", oferta_unica: "Oferta única", modificacion_excesiva: "Modificación excesiva", plazo_corto: "Plazo corto",
    procedimiento_inadecuado: "Procedimiento inadecuado", emergencia_injustificada: "Emergencia injustificada", concurrencia: "Falta de concurrencia", modificaciones_prorrogas: "Modificados y prórrogas", plazos: "Plazos", criterios_adjudicacion: "Criterios de adjudicación"};
  const filas = Array.from(valCat, (d) => ({...d, alerta: NOM[d.alerta] ?? d.alerta, categoria: NOM[d.categoria_sindicatura] ?? d.categoria_sindicatura}));
  display(Inputs.table(filas, {
    columns: ["alerta", "categoria", "n_categoria", "n_ambas", "odds_ratio", "p_fisher", "q_bh"],
    header: {alerta: "Alerta del observatorio", categoria: "Incidencia de la Sindicatura", n_categoria: "Contratos con esa incidencia", n_ambas: "…que también tienen la alerta", odds_ratio: "Odds ratio (veces)", p_fisher: "p (Fisher)", q_bh: "p ajustada"},
    format: {odds_ratio: (d) => Number.isFinite(d) ? d.toFixed(1).replace(".", ",") : "—", q_bh: (d) => d == null ? "—" : d.toFixed(3).replace(".", ","), p_fisher: (d) => d < 0.001 ? "< 0,001" : d.toFixed(3).replace(".", ",")},
    sort: "p_fisher", select: false, rows: 12
  }));
}
```

El contraste admite un ejercicio de diferencia y normaliza los códigos eliminando signos y sufijos de lote. El órgano debe figurar en las equivalencias de la entidad fiscalizada. Se excluyen expedientes repetidos entre informes, menciones fuera del cuadro y casos con varias candidaturas del mismo órgano. Las alegaciones permiten recuperar una referencia explícita del documento. Los hallazgos se extraen del cuerpo del informe.

La selección de la Sindicatura responde a sus propios criterios. Los resultados describen esta muestra. Un registro sin incidencia asignada puede contener observaciones que el sistema no ha conseguido vincular. La columna de *p* ajustada aplica el procedimiento de Benjamini y Hochberg al conjunto de parejas contrastadas en esta tabla. La sección de contraste hace el mismo ajuste, por separado, para la relación de cada alerta con cualquier incidencia.

El *odds ratio* compara la proporción de contratos con incidencia respecto a los que no la tienen entre los grupos
con y sin alerta (1 indica ausencia de asociación). El valor *p* de Fisher mide la probabilidad de obtener una
asociación al menos tan extrema si las dos variables fueran independientes.

```js
const val = await leerParquet(FileAttachment("data/validacion_prediccion.parquet"));
const hastaValidacion = d3.max(Array.from(val), (d) => d.hasta) ?? resumenValidacion.control_interno?.hasta;
```

**2. Ayuntamiento a ayuntamiento** (informes de control interno, 2021–${hastaValidacion}). Se entrena con 2021 y 2022
y se evalúa desde 2023. La tabla permite comprobar si añadir las alertas al tamaño del ayuntamiento mejora la predicción
de omisiones de fiscalización y acuerdos contrarios a reparos.

```js
{
  const M = {solo_tamano: "Solo tamaño", tamano_e_indicadores: "Tamaño e indicadores", solo_indicadores: "Solo indicadores", "incidencia_año_anterior": "Incidencia el año anterior"};
  const filas = Array.from(val, (d) => ({...d}));
  const t = d3.rollups(filas, (v) => Object.fromEntries(v.map((d) => [d.etiqueta, d.auc_prueba])), (d) => d.modelo)
    .map(([m, v]) => ({modelo: M[m] ?? m, ofp: v.ofp, aco: v.aco}));
  const auc = (d) => Number.isFinite(d) ? d.toFixed(2).replace(".", ",") : "—";
  display(Inputs.table(t, {
    header: {modelo: "Modelo", ofp: "AUC omisión de fiscalización", aco: "AUC acuerdos contra reparos"},
    format: {ofp: auc, aco: auc},
    select: false, rows: 5
  }));
}
```

Un AUC de 0,5 equivale al azar y 1 equivale al acierto perfecto. Las alertas sirven para escoger contratos que revisar. La comparación municipal se hace por tramos de población y una alerta aislada carece de valor como calificación del ayuntamiento.

## Del presupuesto al pago

El [buscador](./explorar) agrupa por NIF de persona jurídica y conserva cada registro por separado. PLACSP y REGCON pueden publicar la misma adjudicación. Las fichas señalan las coincidencias por identificador del enlace. Cuando hay varios adjudicatarios en PLACSP, las cuantías disponibles por lote deben identificar a los mismos adjudicatarios y sumar el importe del expediente al céntimo. Una participación sin cuantía verificable cuenta como contrato y queda fuera de las sumas por empresa.

En [REGCON](./contratos#reparto-regcon) se cuenta una sola vez cada inscripción, incluso si figura en el fichero general y en el de la DANA. Se toma la primera fecha válida de adjudicación. Si falta, se utiliza la formalización y, en último término, el año de inscripción. El fichero de origen se busca siempre por año de inscripción.

Si todas las filas identifican a una única empresa y el registro está completo, le corresponde el total. Con varios adjudicatarios, se exige un desglose inequívoco por lote o por NIF, que las cuantías sin IVA sumen la adjudicación al céntimo y que los importes totales de las filas coincidan con los definitivos. Cada [inscripción con varias filas](./contratos#reparto-regcon) muestra el criterio, el cálculo y el enlace al registro de origen. Si falta información, el importe del contrato sigue en el total del órgano y el listado de empresas explica por qué queda sin repartir. Los [ejemplos y controles](https://github.com/bbotella/observatorio-gasto-valenciano/blob/main/docs/fuentes/gva_oberta.md#contratos-lotes-y-adjudicatarios) permiten reproducir el cálculo.

Para las [ayudas](./fondos), el NIF y el código BDNS permiten comparar concesiones de una misma convocatoria. El identificador de concesión, el código, el NIF y la fecha se comprueban antes de añadir la condición de ayuda de Estado o *de minimis*. Una previsión en un plan estratégico o una asignación plurianual tiene su propio significado y no acredita el pago.

Los [movimientos de la Generalitat](./tesoreria) se cotejan con NEFIS por periodo y partida común. Solo se muestra una vinculación nominal a un tercero cuando la razón social normalizada corresponde a un único NIF de persona jurídica y no hay endoso. La publicación carece de una clave común que permita enlazar cada factura con su contrato. El portal muestra hasta dónde llega la evidencia en cada registro.

Las [cuentas municipales](./cuentas) distinguen el presupuesto consolidado del ayuntamiento y sus entidades dependientes de las cifras del ayuntamiento por separado. Solo se comparan las mismas fases, capítulos y ejercicios. Cuando falta un dato de Hacienda se indica si proviene de la Sindicatura, de Rendición de Cuentas, del ayuntamiento o de un boletín provincial. Una casilla vacía puede reflejar una publicación pendiente o una diferencia sin resolver.

Para los [convenios](./subvenciones#ayudas-convenios) se revisan las partes, el objeto, el importe y las fechas. Una subvención que se formaliza mediante un convenio se cuenta una vez. En [servicios sociales](./sociales) se coteja la concesión con el conjunto de anualidades del bloque a cargo de la Generalitat. La parte de la entidad local se muestra por separado. Las adendas se aplican por la variación que introducen sobre la dotación original.

Los [recursos de contratación](./contratos#recursos) corresponden a una selección de resoluciones revisadas. Se comprueba el órgano, la referencia, el objeto y la fecha antes de enlazar cada licitación. Puede haber más de una resolución sobre el mismo expediente.

En [los convenios de Fisabio](./subvenciones#fisabio), la comparación exige una inscripción única, la identificación de la fundación y la fecha completa. Se distingue la obligación recogida en cada libro del importe total del convenio. Los registros autonómicos y los de la fundación se solapan. Los textos confidenciales quedan fuera de la consulta.

Las [alcaldías](./cargos#alcaldias) se refieren al inicio de cada legislatura. El escrutinio del BOE permite comparar los concejales electos con la escala por población y los datos de participación con los de la Generalitat. Se conservan las diferencias y las votaciones repetidas. El resultado electoral por sí mismo no identifica a quien ocupa hoy la alcaldía.

Los [programas europeos](./europa) distinguen el coste de una operación, la tasa de cofinanciación y el importe neto atribuido a un socio de investigación. Las ubicaciones del ICV son puntos de actuación. Una misma operación puede estar en varias localidades. El mapa del coste FEDER excluye las operaciones con destino compartido.

En el [listado de operaciones FEDER](https://bbotella.github.io/observatorio-gasto-valenciano/europa?vista=feder) se suman los tramos de cada beneficiario por indicador y se comprueba que todos los indicadores dan el mismo coste. Cada parte se cuenta una vez. En el programa plurirregional, las operaciones con otras comunidades se muestran con el coste conjunto, sin atribuirlo a la Comunitat Valenciana. El contraste con la Comisión se limita al programa regional en el mismo corte.

La [lista de perceptores finales del Plan de Recuperación](https://bbotella.github.io/observatorio-gasto-valenciano/europa?vista=mrr) se publica para toda España. Se comparan las [cien posiciones y su desglose](https://github.com/bbotella/observatorio-gasto-valenciano/blob/main/docs/fuentes/perceptores_mrr.md) con los documentos del Estado y se enlazan las fichas por NIF. Los importes de distintas fechas son acumulados. La sede de una entidad no determina dónde se ejecutó el gasto. Dejar de figurar entre las cien primeras tampoco indica que haya dejado de recibir fondos.

En el marco 2021–2027, cada [comunicación a la Comisión Europea](https://cohesiondata.ec.europa.eu/d/3git-md5z) acumula lo declarado desde el inicio. La comparación conserva el presupuesto vigente en cada envío. El plan aprobado más reciente se muestra aparte, porque puede haber cambiado la asignación entre prioridades. Los códigos de respuesta a catástrofes permiten localizar partidas que conviene examinar. Por sí solos no identifican una obra ni un pago por la DANA. El [contraste territorial](https://github.com/bbotella/observatorio-gasto-valenciano/blob/main/docs/fuentes/programas_ue.md) comprueba el importe de las operaciones seleccionadas y el gasto declarado por intervención para el mismo corte y revisión.

## Ayudas estatales

En las [ayudas por la DANA](./inversiones) se identifican las concesiones del Estado a ayuntamientos y diputaciones mediante su NIF vigente en DIR3. Se mantiene una comprobación documental del anexo de obras, dos límites de ayuda, las renuncias de accesibilidad y adaptación, y las resoluciones del ciclo del agua. Se revisan los convenios de agenda urbana cuando el título y el receptor no concuerdan y se dejan fuera del reparto los importes dudosos. El [detalle de las fuentes y controles](https://github.com/bbotella/observatorio-gasto-valenciano/blob/main/docs/fuentes/dana_estado.md) explica el alcance de cada cifra. No se acumulan cantidades con las del visor de inversiones ni se atribuyen los importes de las empresas de agua a los ayuntamientos.

## Fuentes

El [inventario actualizado](./estado) recoge la cobertura por serie, las descargas, las revisiones y los avisos. Se conservan los cortes válidos cuando falla un control. En las comparaciones de [servicios municipales](./servicios) se exige el mismo tipo de gestión, ejercicio, programa y tramo de población. La [ficha municipal](./entidad) muestra la cobertura propia del ayuntamiento.

La siguiente tabla resume las fuentes principales. El [catálogo detallado](https://github.com/bbotella/observatorio-gasto-valenciano/blob/main/docs/fuentes/series_portal.md) explica los límites de las series adicionales. El [caso del Fondo de Cooperación](https://github.com/bbotella/observatorio-gasto-valenciano/blob/main/docs/fuentes/fondo_cooperacion.md) permite reproducir las comparaciones de anexos, concesiones y tesorería.

| Fuente | Contenido | Reutilización |
|---|---|---|
| [Plataforma de Contratación del Sector Público](https://contrataciondelsectorpublico.gob.es/) | Licitaciones, adjudicaciones y contratos menores de todas las administraciones (2019–) | Ley 37/2007 y RD 1495/2011, con cita de la fuente |
| [TED — Diario Oficial de la UE](https://ted.europa.eu/) | Anuncios de contratos por encima de los umbrales europeos | Reutilización libre (Decisión 2011/833/UE) |
| [Dades obertes GVA](https://dadesobertes.gva.es/) | Registro Oficial de Contratos, ayudas concedidas (con importe pagado), grupos de interés (REGIA), ejecución presupuestaria, registros de fundaciones, asociaciones y cooperativas | CC BY 4.0 |
| [Base de Datos Nacional de Subvenciones](https://www.infosubvenciones.es/) | Convocatorias y concesiones (últimos 4 años) | Aviso legal del SNPSAP |
| [Ministerio de Hacienda — CONPREL](https://serviciostelematicosext.hacienda.gob.es/SGFAL/CONPREL) | Presupuestos y liquidaciones de las entidades locales | Ley 37/2007 |
| [Ministerio de Hacienda — Inventario de Entes del Sector Público Local](https://serviciostelematicosext.hacienda.gob.es/sgcief/InventarioBDGEL) | Sociedades, fundaciones, consorcios y organismos de las entidades locales, con su NIF | Ley 37/2007 |
| [Sindicatura de Comptes](https://www.sindicom.gva.es/) | Informes de control interno de entidades locales y de fiscalización de la contratación | Documentos públicos, con cita |
| [BOE — BORME](https://www.boe.es/diario_borme/) | Actos inscritos en el Registro Mercantil (Alicante, Castellón, Valencia) | Condiciones de reutilización del BOE |
| [BOE](https://www.boe.es/datosabiertos/) y [DOGV](https://dogv.gva.es/) | Normas consolidadas, decretos de ayudas, nombramientos y ceses de altos cargos, leyes de presupuestos | Condiciones de reutilización del BOE y del DOGV |
| [Institut Cartogràfic Valencià](https://icv.gva.es/) | Partido gobernante municipal, municipios afectados por la DANA | CC BY 4.0 |
| [Junta Electoral Central](https://www.juntaelectoralcentral.es/) y [BOE](https://www.boe.es/) | Resúmenes del escrutinio general de las elecciones municipales y repeticiones de votación | Documentos públicos, con cita |
| [Dades Obertes](https://dadesobertes.gva.es/es/dataset/pre-result-elec-local-2023) | Participación por mesa en las elecciones municipales | Datos abiertos, con cita |
| [Fundación Fisabio](https://fisabio.san.gva.es/es/fisabio/fisabio-abierta-portal-de-transparencia/cifras/convenios/) | Inscripción y obligaciones económicas en los libros de convenios | Documentos públicos, con cita |
| [INE](https://www.ine.es/) | Padrón municipal | Ley 37/2007 |

## Limitaciones conocidas

- **Contratos.** La fecha de publicación es la del primer anuncio de licitación entre todas las versiones
  de la entrada; 29.223 licitaciones no tienen anuncio de licitación y no se evalúa su plazo. En los
  contratos armonizados el plazo se cuenta desde el envío al DOUE, que no publica PLACSP: se mide desde la
  publicación en el perfil con 5 días de margen. Algunos lotes repiten el presupuesto total del expediente,
  y algunos importes adjudicados son el presupuesto y no la oferta. Las reglas de texto de las revisiones
  fallan cuando el objeto no nombra la causa (una DANA sin la palabra «DANA»). Para estimar los días hábiles
  se descuentan los festivos de la columna valenciana de los [calendarios laborales del BOE](https://administracion.gob.es/informacion/calendarios/laborales),
  incluidos los recuperables. Si aún falta el calendario de un año se estiman los festivos habituales.
  Se omiten las fiestas locales. Una alerta por un solo día requiere contrastar el calendario administrativo
  aplicable al expediente.
- **Subvenciones.** La BDNS no distingue explícitamente las subvenciones nominativas; se detectan por el
  texto (tipo, título, descripción y bases reguladoras). En la Generalitat, «beneficiario también
  contratista» exige que la subvención y el contrato sean del **mismo organismo**: la misma entidad (FGV,
  IVACE, Labora, Turisme…) o la misma área de gobierno (educación, sanidad, agricultura…), emparejando por
  nombre los concedentes de la BDNS con los órganos de contratación. Como las consellerias cambian de nombre
  en cada legislatura, dos consellerias que comparten un área cuentan como el mismo organismo. El cruce entre
  organismos distintos solo se señala con importes grandes (500.000 € o más en la subvención y en los
  contratos). 13 concesiones (130 M€) que son pagos de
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
