---
title: Financiación de los partidos
toc: true
---

# Financiación de los partidos

<div class="warning" label="Cómo leer esta página">
Reúne el dinero público que reciben los partidos y sus grupos en la Comunitat Valenciana y lo que dicen de sus cuentas
la Sindicatura de Comptes y el Tribunal de Cuentas. Son <strong>indicios para revisar, no acusaciones</strong>: casi todo lo que
aparece aquí es legal y está fiscalizado. No se muestran personas físicas (donantes, administradores ni proveedores
particulares).
</div>

```js
import {leerParquet} from "./components/parquet.js";
import {div as bloqueEnlaces, links as relacionados} from "./components/ui.js";
display(bloqueEnlaces("ogv",relacionados(["./investigaciones#partidos", "Proveedores y contratos →"],["./cargos", "Contexto político →"],["./contraste?vista=gobierno", "Cambio de gobierno municipal →"])));
```

```js
import {meur, nf, pct, num, filas, ejeEur} from "./components/fmt.js";
const electoral = filas(await leerParquet(FileAttachment("data/partidos_subvencion_electoral.parquet")));
const funcionamiento = filas(await leerParquet(FileAttachment("data/partidos_funcionamiento.parquet")));
import {cortesGrupos} from "./components/estado.js";
const fuentesDotaciones = await FileAttachment("data/estado.json").json();
const dotaciones = filas(await leerParquet(FileAttachment("data/partidos_dotaciones.parquet")));
const grupos = filas(await leerParquet(FileAttachment("data/partidos_grupos_parlamentarios.parquet")));
const nifPartido = filas(await leerParquet(FileAttachment("data/partidos_grupos_nif_partido.parquet")));
const proveedores = filas(await leerParquet(FileAttachment("data/partidos_proveedores_contratistas.parquet")));
const deuda = filas(await leerParquet(FileAttachment("data/partidos_deuda.parquet")));
const ciclo = filas(await leerParquet(FileAttachment("data/ciclo_electoral_resumen.parquet")));
const cicloObras = filas(await leerParquet(FileAttachment("data/ciclo_electoral_obras.parquet")));
const cicloFin = filas(await leerParquet(FileAttachment("data/ciclo_electoral_financiacion.parquet")));
const transf = filas(await leerParquet(FileAttachment("data/partidos_transferencias_grupos.parquet")));
const bancos = filas(await leerParquet(FileAttachment("data/partidos_bancos_acreedores.parquet")));
const emergentes = filas(await leerParquet(FileAttachment("data/partidos_proveedores_cambio_gobierno.parquet")));
const instrumentales = filas(await leerParquet(FileAttachment("data/partidos_instrumentales_comunicacion.parquet")));
const eur = (d) => d == null ? "—" : meur(d);
const euros = (d) => d == null ? "—" : `${nf.format(Math.round(d))} €`;
// Nombres legibles de partidos y grupos (en los datos vienen en mayúsculas o con códigos)
const PARTIDO = {PP: "PP", PSOE: "PSOE", COMPROMIS: "Compromís", CS: "Ciudadanos", Cs: "Ciudadanos", VOX: "Vox", PODEM: "Podem", PODEMOS: "Podemos",
  "UP-EUPV": "Unides Podem–EUPV", EUPV: "EUPV", UNIDES_PODEM: "Unides Podem", NO_ADSCRITS: "Diputados no adscritos",
  "PARTIDO POPULAR": "PP", "PARTIDO SOCIALISTA OBRERO ESPAÑOL": "PSOE", "COALICIÓN COMPROMÍS:BLOC-INICIATIVA-VERDSEQUO": "Compromís",
  "CIUDADANOS-PARTIDO DE LA CIUDADANIA": "Ciudadanos", "ESQUERRA UNIDA DEL PAÍS VALENCIÀ": "EUPV"};
const partido = (d) => d == null ? "—" : PARTIDO[d] ?? d;
const ELECCION = {generales: "Generales", europeas: "Europeas", autonomicas: "Autonómicas", municipales: "Municipales", Corts: "Les Corts"};
const proceso = (d) => d == null ? "—" : d.replace(/^([A-Za-z]+)[_ ](\d{4})$/, (m, t, a) => `${ELECCION[t] ?? t} ${a}`);
const pValor = (d) => d == null ? "—" : d < 0.001 ? "< 0,001" : d.toFixed(3).replace(".", ",");
const puntos = (d) => d == null ? "—" : `${d > 0 ? "+" : ""}${(d * 100).toFixed(1).replace(".", ",")} puntos`;
const CATEGORIA = {eventos_fiestas: "Fiestas y eventos", obras_visibles: "Obras visibles", publicidad_comunicacion: "Publicidad y comunicación", resto: "Resto del gasto", total: "Todo el gasto"};
```

## Subvenciones electorales de Les Corts

Por cada elección a Les Corts, la Generalitat paga a cada partido una cantidad por escaño y por voto (en 2023, 13.923 € por
escaño y 0,70 € por voto), con un **anticipo** antes de las elecciones y la **liquidación** después, una vez la Sindicatura
de Comptes fiscaliza los gastos. *Subvencionable* es lo que la Sindicatura admite; *concedido* es lo que registra la Base
de Datos Nacional de Subvenciones (anticipo y liquidación, solo 2023).

```js
const e23 = electoral.filter((d) => d.eleccion === 2023);
const devolver = e23.filter((d) => d.anticipo_a_devolver > 0);
```

<div class="grid grid-cols-2">
${devolver.map((d) => htl.html`<div class="card"><h2>${partido(d.formacion)}: anticipo por encima de la subvención final</h2>
<span class="big">${euros(d.anticipo_a_devolver)}</span>
<p class="muted">Cobró ${euros(d.anticipo)} de anticipo y la subvención final es ${euros(d.subvencionable)}.
${d.reintegrado > 0 ? `Reintegrado: ${euros(d.reintegrado)} según los datos de ayudas de la Generalitat (la BDNS no publica reintegros); la diferencia con lo calculado puede deberse a intereses o a ajustes de la liquidación.` : "No consta el reintegro."}</p></div>`)}
</div>

```js
display(Inputs.table(electoral, {
  columns: ["eleccion", "formacion", "escanos", "votos", "por_resultado", "gastos_declarados", "subvencionable", "anticipo", "concedido_bdns", "anticipo_a_devolver", "reintegrado"],
  header: {eleccion: "Elección", formacion: "Formación", escanos: "Escaños", votos: "Votos", por_resultado: "Por resultado", gastos_declarados: "Gastos declarados", subvencionable: "Subvencionable", anticipo: "Anticipo", concedido_bdns: "Concedido (BDNS)", anticipo_a_devolver: "A devolver", reintegrado: "Reintegrado"},
  format: {eleccion: String, formacion: partido, escanos: num, votos: num, por_resultado: euros, gastos_declarados: euros, subvencionable: euros, anticipo: euros, concedido_bdns: euros, anticipo_a_devolver: euros, reintegrado: euros},
  width: {eleccion: 70, formacion: 150, escanos: 70, votos: 90, por_resultado: 110, gastos_declarados: 130, subvencionable: 120, anticipo: 100, concedido_bdns: 130, anticipo_a_devolver: 100, reintegrado: 100},
  sort: "eleccion", reverse: true, rows: 14, select: false
}));
```

En 2015, 2019 y 2023 la Sindicatura **no propuso reducir** ninguna subvención. En 2023, lo concedido a PP, PSOE,
Compromís y Vox coincide al euro con lo subvencionable.

## Subvención anual de funcionamiento

```js
const conFormula = funcionamiento.filter((d) => d.importe_formula != null);
const periodoFormula = d3.extent(conFormula, (d) => d.anio).join("–");
```

La Generalitat paga cada año a los partidos con representación en Les Corts una subvención de funcionamiento.
El gráfico recoge todas las concesiones disponibles.
${conFormula.length ? `Para ${periodoFormula}, la estimación basada en los resultados de 2023 es de ${euros(conFormula[0].eur_escano)} por escaño y ${conFormula[0].eur_voto.toFixed(2).replace(".", ",")} € por voto.` : ""}

```js
display(Plot.plot({
  marginLeft: 70, height: 260, y: {label: "Euros", grid: true, tickFormat: ejeEur}, x: {label: null, type: "band"},
  color: {legend: true},
  marks: [Plot.barY(funcionamiento, Plot.groupX({y: "sum"}, {x: (d) => String(d.anio), y: "importe", fill: (d) => partido(d.partido), tip: {format: {y: (d) => euros(d), fill: true, x: true}}})), Plot.ruleY([0])]
}));
```

## Grupos parlamentarios de Les Corts

Cada grupo recibe una parte fija y otra por diputado. La Sindicatura revisa su justificación dentro del informe de las
cuentas de Les Corts.

El presupuesto de los grupos recoge la dotación prevista en las bases de ejecución. Las cantidades justificadas se consultan por separado en los informes de fiscalización.

```js
display(cortesGrupos(fuentesDotaciones, true));
```

**Asignación de cada grupo**

```js
const corts = dotaciones.filter((d) => d.administracion === "CORTS");
display(Inputs.table(corts, {
  columns: ["ejercicio", "partido", "concejales", "importe", "importe_por_cargo"],
  header: {ejercicio: "Año", partido: "Grupo", concejales: "Diputados", importe: "Asignación", importe_por_cargo: "Por diputado"},
  format: {ejercicio: String, partido, importe: euros, importe_por_cargo: euros},
  width: {ejercicio: 70, partido: 180, concejales: 100, importe: 130, importe_por_cargo: 130},
  sort: "ejercicio", reverse: true, rows: 10, select: false
}));
```

**Lo que dice la Sindicatura de su justificación**

```js
display(Inputs.table(grupos, {
  columns: ["ejercicio", "grupo", "subvencion_total", "subvencion_no_justificada", "reintegros", "fecha_entrega_cuentas", "n_incidencias"],
  header: {ejercicio: "Año", grupo: "Grupo", subvencion_total: "Subvención", subvencion_no_justificada: "No justificada", reintegros: "Reintegros", fecha_entrega_cuentas: "Entrega de cuentas", n_incidencias: "Incidencias"},
  format: {ejercicio: String, grupo: partido, subvencion_total: euros, subvencion_no_justificada: euros, reintegros: euros, fecha_entrega_cuentas: (d) => d == null || d === "N/A" ? "No consta" : d},
  width: {ejercicio: 55, grupo: 140, subvencion_total: 110, subvencion_no_justificada: 115, reintegros: 90, fecha_entrega_cuentas: 135, n_incidencias: 90},
  sort: "ejercicio", reverse: true, rows: 8, select: false
}));
```

## Indicios de financiación irregular: cuatro pistas

Los casos juzgados en la Comunitat Valenciana (Gürtel, Taula, Erial, Brugal, Imelsa) siguen unas pocas vías: dinero
institucional que acaba en el partido, bancos que prestan al partido y contratan con sus gobiernos, empresas que ganan
peso con un gobierno con el que se reúnen, y entes públicos instrumentales usados para pagar servicios de comunicación.
Estas tablas buscan esas pautas en los datos públicos. **Ninguna prueba una irregularidad**: señalan dónde mirar.

### 1. Lo que los grupos de Les Corts pasan a su partido

La Sindicatura de Comptes recoge en sus informes la aportación de cada grupo parlamentario a su partido. La subvención
es para el funcionamiento del grupo; transferir una parte grande al partido, o no informar de ello, merece revisión.

```js
display(Inputs.table(transf, {
  columns: ["ejercicio", "grupo", "subvencion", "aportacion_partido", "cuota_al_partido", "estado"],
  header: {ejercicio: "Año", grupo: "Grupo", subvencion: "Subvención", aportacion_partido: "Aportación al partido", cuota_al_partido: "% de la subvención", estado: "Estado"},
  format: {ejercicio: String, grupo: partido, subvencion: euros, aportacion_partido: euros, cuota_al_partido: (d) => d == null ? "—" : pct.format(d), estado: (d) => d ? d.charAt(0).toUpperCase() + d.slice(1) : "—"},
  width: {ejercicio: 55, grupo: 130, subvencion: 110, aportacion_partido: 150, cuota_al_partido: 135, estado: 200},
  sort: "ejercicio", reverse: true, rows: 12, select: false
}));
```

### 2. Bancos acreedores de partidos que contratan con sus gobiernos

Bancos con deuda de un partido (cuentas de los partidos) o que financiaron sus campañas (Sindicatura y Tribunal de
Cuentas), y sus contratos en la Comunitat Valenciana: con administraciones gobernadas por ese partido en la fecha del
contrato y con las demás. *Referencia* es la parte de todo el gasto contratado que corresponde a administraciones de
ese partido: una cuota del banco muy por encima merece revisión. Los grandes bancos contratan con todas las
administraciones y las operaciones de crédito siguen la deuda de cada una; el nombre del banco se empareja por texto.

```js
display(Inputs.table(bancos, {
  columns: ["banco", "partido_acreedor", "cuota_gobierno_partido", "cuota_referencia", "importe_gobierno_partido", "importe_otros", "contratos_gobierno_partido", "contratos_otros", "deuda_max"],
  header: {banco: "Banco", partido_acreedor: "Partido deudor", deuda_max: "Deuda máxima", contratos_gobierno_partido: "Contratos con sus gobiernos", importe_gobierno_partido: "Importe con sus gobiernos", contratos_otros: "Contratos con otros", importe_otros: "Importe con otros", cuota_gobierno_partido: "Cuota con sus gobiernos", cuota_referencia: "Referencia"},
  format: {partido_acreedor: partido, deuda_max: eur, importe_gobierno_partido: eur, importe_otros: eur, contratos_gobierno_partido: num, contratos_otros: num, cuota_gobierno_partido: (d) => d == null ? "—" : pct.format(d), cuota_referencia: (d) => d == null ? "—" : pct.format(d)},
  width: {banco: 150, partido_acreedor: 110, cuota_gobierno_partido: 170, cuota_referencia: 90, importe_gobierno_partido: 190, importe_otros: 140, contratos_gobierno_partido: 200, contratos_otros: 150, deuda_max: 120},
  rows: 12, select: false
}));
```

### 3. Proveedores que ganan peso tras el cambio de gobierno y se reúnen con cargos

Empresas cuya cuota en un órgano de contratación sube mucho desde julio de 2023 (comparación con la legislatura
anterior) y que además figuran en el registro de grupos de interés de la Generalitat (REGIA) con reuniones con cargos.
Muchas son concesiones grandes (residuos, transporte) que se licitan cada muchos años.

```js
display(Inputs.table(emergentes, {
  columns: ["proveedor", "organo_nombre", "cuota_base", "cuota_estudio", "importe_estudio", "n_reuniones", "primera_reunion", "no_competitivos"],
  header: {proveedor: "Proveedor", organo_nombre: "Órgano", cuota_base: "Cuota antes", cuota_estudio: "Cuota desde jul. 2023", importe_estudio: "Importe desde jul. 2023", n_reuniones: "Reuniones (REGIA)", primera_reunion: "Primera reunión", no_competitivos: "Sin concurrencia tras reunión"},
  format: {cuota_base: (d) => pct.format(d), cuota_estudio: (d) => pct.format(d), importe_estudio: eur, n_reuniones: num, no_competitivos: num, primera_reunion: (d) => d == null ? "—" : new Date(d).toLocaleDateString("es-ES")},
  width: {proveedor: 200, organo_nombre: 220, cuota_base: 90, cuota_estudio: 150, importe_estudio: 170, n_reuniones: 130, primera_reunion: 120, no_competitivos: 210},
  rows: 12, select: false
}));
```

### 4. Entes instrumentales que contratan comunicación y publicidad

Empresas, fundaciones y consorcios públicos (autonómicos y dependientes de entidades locales) que contratan
publicidad, comunicación, encuestas o gabinete de prensa con un mismo proveedor: **menores encadenados** (tres o más en
12 meses) o un proveedor que concentra la mitad o más de ese gasto del ente. La vía de Taula e Imelsa fue pagar desde
empresas públicas servicios que no se prestaban al ente.

```js
display(Inputs.table(instrumentales, {
  columns: ["ente", "proveedor", "contratos", "menores", "max_menores_12m", "importe", "cuota_en_ente", "cuota_preelectoral"],
  header: {ente: "Ente", proveedor: "Proveedor", contratos: "Contratos", menores: "Menores", max_menores_12m: "Máx. de menores en 12 meses", importe: "Importe", cuota_en_ente: "Cuota en el ente", cuota_preelectoral: "En meses preelectorales"},
  format: {importe: eur, contratos: num, menores: num, max_menores_12m: num, cuota_en_ente: (d) => pct.format(d), cuota_preelectoral: (d) => d == null ? "—" : pct.format(d)},
  width: {ente: 220, proveedor: 200, contratos: 80, menores: 80, max_menores_12m: 200, importe: 90, cuota_en_ente: 130, cuota_preelectoral: 180},
  rows: 12, select: false
}));
```

## Dotaciones a grupos municipales y provinciales

Las publicaciones de los ayuntamientos de València y Alicante detallan las asignaciones por grupo. La Diputación de Alicante permite consultar lo abonado. Cada institución publica a su ritmo. El total de la Diputación de Valencia carece de desglose por grupo y queda fuera de esta comparación.

```js
display(cortesGrupos(fuentesDotaciones, false));
```

**Histórico por grupo**

```js
const locales = dotaciones.filter((d) => d.administracion !== "CORTS");
display(Inputs.table(locales, {
  columns: ["nombre_administracion", "ejercicio", "partido", "concejales", "importe", "importe_por_cargo", "reintegrado"],
  header: {nombre_administracion: "Administración", ejercicio: "Año", partido: "Grupo", concejales: "Cargos", importe: "Dotación", importe_por_cargo: "Por cargo", reintegrado: "Reintegrado"},
  format: {ejercicio: String, partido, importe: euros, importe_por_cargo: euros, reintegrado: euros},
  width: {nombre_administracion: 220, ejercicio: 60, partido: 150, concejales: 70, importe: 110, importe_por_cargo: 100, reintegrado: 110},
  sort: "ejercicio", reverse: true, rows: 10, select: false
}));
```

### Dotaciones pagadas al NIF del partido

El Tribunal de Cuentas pide que los grupos tengan NIF y cuenta propios, distintos de los del partido, para que la dotación
no acabe financiando al partido. Estas concesiones de ayuntamientos figuran en la BDNS con el **NIF del partido**.

Se han comprobado con los decretos y acuerdos que los propios ayuntamientos adjuntan en la BDNS y con el informe de la Sindicatura de Comptes sobre los grupos municipales (diciembre de 2026):
- En **Calp** y **Nules** el pago al NIF del partido está **confirmado** por los decretos.
- En **Almoradí** e **Ibi** la Sindicatura constata que no se exigía al grupo NIF ni cuenta propios.
- El caso del PP en **Pinoso** parece un registro duplicado.
- Los demás no se pueden verificar sin el decreto de pago.

No consta a quién pertenece la cuenta bancaria. Pagar al NIF del partido no prueba que el dinero se gastara fuera del grupo, pero hace que la dotación pública llegue directamente al partido, algo que el Tribunal de Cuentas considera inadmisible.

```js
display(Inputs.table(nifPartido, {
  columns: ["concedente", "partido", "importe", "desde", "hasta", "comprobacion", "beneficiario", "concesiones"],
  header: {concedente: "Ayuntamiento", partido: "Partido", beneficiario: "Beneficiario", concesiones: "Concesiones", importe: "Importe", desde: "Desde", hasta: "Hasta", comprobacion: "Comprobación"},
  format: {importe: euros, desde: String, hasta: String, comprobacion: (d) => d ?? "—"},
  width: {concedente: 200, partido: 60, beneficiario: 240, concesiones: 100, importe: 80, desde: 50, hasta: 50, comprobacion: 420}, rows: 10, select: false
}));
```

## Proveedores de campaña que también contratan con la administración

La Sindicatura y el Tribunal de Cuentas solo nombran a los proveedores y bancos de las campañas que **no informaron** de lo
que facturaron (art. 133 LOREG); la lista completa no se publica. Estos coinciden por nombre con adjudicatarios de contratos
públicos en la Comunitat Valenciana. La coincidencia de nombre no prueba que sean la misma empresa, y trabajar para una
campaña y para la administración es legal.

```js
display(Inputs.table(proveedores, {
  columns: ["proceso", "formacion", "tipo", "nombre", "contratos", "importe", "desde", "hasta"],
  header: {proceso: "Elecciones", formacion: "Formación", tipo: "Tipo", nombre: "Proveedor", contratos: "Contratos", importe: "Importe", desde: "Desde", hasta: "Hasta"},
  format: {proceso, formacion: partido, tipo: (d) => ({proveedor: "Proveedor", entidad_financiera: "Banco o entidad financiera"})[d] ?? d, importe: eur, desde: String, hasta: String},
  width: {proceso: 110, formacion: 140, tipo: 110, nombre: 190, contratos: 75, importe: 80, desde: 50, hasta: 50}, rows: 12, select: false
}));
```

## Deuda bancaria de los partidos

Deuda con entidades de crédito al cierre de cada ejercicio, según las cuentas que publican los propios partidos (PP en
el ámbito estatal; Compromís, Ciudadanos y EUPV). Vox, Sumar, PSOE y Podemos impiden la descarga automática de sus webs.

```js
display(Inputs.table(deuda, {
  columns: ["partido", "entidad", "ejercicio", "deuda_entidades_credito"],
  header: {partido: "Partido", entidad: "Entidad", ejercicio: "Año", deuda_entidades_credito: "Deuda bancaria"},
  format: {partido, ejercicio: String, deuda_entidades_credito: euros}, sort: "ejercicio", reverse: true, rows: 10, select: false
}));
```

## Gasto municipal antes de las elecciones locales

¿Concentran los ayuntamientos antes de las elecciones los contratos que dan visibilidad? Se compara la parte del gasto
anual de cada categoría adjudicada de diciembre a mayo en 2023 (elecciones del 28 de mayo) con los mismos meses de 2022,
2024, 2025 y 2026. [Cómo se definieron los periodos de comparación](https://github.com/bbotella/observatorio-gasto-valenciano/blob/main/docs/analisis/ciclo_electoral.md).

Cómo leer las tablas: «Dic.–may. 2023» es la parte del gasto del año adjudicada esos meses antes de las elecciones, y «Otros años»,
la media de los mismos meses en los años de comparación. La **mediana de la diferencia** es la diferencia típica entre ambas en cada
ayuntamiento, en puntos porcentuales. **p** es la probabilidad de encontrar una diferencia así por puro azar (prueba de Wilcoxon):
por debajo de 0,05 se considera significativa.

```js
display(Inputs.table(ciclo, {
  columns: ["categoria", "ayuntamientos", "cuota_pre_2023", "cuota_pre_ref_media", "mediana_dif_pre", "pct_suben_pre", "p_wilcoxon_pre"],
  header: {categoria: "Categoría", ayuntamientos: "Ayuntamientos", cuota_pre_2023: "Dic.–may. 2023", cuota_pre_ref_media: "Otros años", mediana_dif_pre: "Mediana de la diferencia", pct_suben_pre: "Ayuntamientos en que sube", p_wilcoxon_pre: "p"},
  format: {categoria: (d) => CATEGORIA[d] ?? d, cuota_pre_2023: (d) => pct.format(d), cuota_pre_ref_media: (d) => pct.format(d), mediana_dif_pre: puntos, pct_suben_pre: (d) => pct.format(d), p_wilcoxon_pre: pValor},
  width: {categoria: 200, ayuntamientos: 110, cuota_pre_2023: 110, cuota_pre_ref_media: 90, mediana_dif_pre: 170, pct_suben_pre: 180, p_wilcoxon_pre: 70},
  select: false
}));
```

Las **obras visibles** (asfaltado, aceras, alumbrado, parques) se adelantan a los meses previos a las elecciones; la
publicidad y las fiestas no cambian. El adelanto **no se explica por los fondos europeos ni por los planes provinciales**:
se mantiene en las obras sin financiación externa conocida.

```js
const FIN = {obras_visibles_fondos_ue: "Con fondos UE", obras_visibles_planes_subvenciones: "Planes provinciales o subvenciones", obras_visibles_sin_mencion: "Sin financiación externa conocida"};
display(Inputs.table(cicloFin, {
  columns: ["categoria", "ayuntamientos", "cuota_pre_2023", "cuota_pre_ref_media", "mediana_dif_pre", "p_wilcoxon_pre"],
  header: {categoria: "Obras visibles", ayuntamientos: "Ayuntamientos", cuota_pre_2023: "Dic.–may. 2023", cuota_pre_ref_media: "Otros años", mediana_dif_pre: "Mediana de la diferencia", p_wilcoxon_pre: "p"},
  format: {categoria: (d) => FIN[d] ?? d, cuota_pre_2023: (d) => pct.format(d), cuota_pre_ref_media: (d) => pct.format(d), mediana_dif_pre: puntos, p_wilcoxon_pre: pValor},
  width: {categoria: 260, ayuntamientos: 110, cuota_pre_2023: 110, cuota_pre_ref_media: 90, mediana_dif_pre: 170, p_wilcoxon_pre: 70},
  select: false
}));
```

Ayuntamientos con más obra visible adjudicada en esa ventana de lo habitual:

```js
display(Inputs.table(cicloObras, {
  columns: ["municipio", "importe", "cuota_pre", "cuota_pre_ref", "exceso_pre"],
  header: {municipio: "Municipio", importe: "Obra visible adjudicada (jun. 2022 – may. 2023)", cuota_pre: "Parte en dic.–may.", cuota_pre_ref: "Otros años", exceso_pre: "Importe por encima de lo habitual"},
  format: {importe: eur, cuota_pre: (d) => pct.format(d), cuota_pre_ref: (d) => pct.format(d), exceso_pre: eur},
  width: {municipio: 180, importe: 300, cuota_pre: 140, cuota_pre_ref: 100, exceso_pre: 230},
  rows: 10, select: false
}));
```

<div class="note" label="Fuentes">
Sindicatura de Comptes (contabilidades electorales de Les Corts, cuentas de Les Corts, grupos municipales), Tribunal de
Cuentas (vía BOE y Congreso), DOGV, Butlletí de Les Corts, webs de transparencia de los partidos y de València, la
Diputación de Alicante y el Ayuntamiento de Alicante, BDNS y PLACSP. <a href="https://github.com/bbotella/observatorio-gasto-valenciano/blob/main/docs/fuentes/financiacion_partidos.md">Fuentes de financiación de los partidos</a>.
</div>
