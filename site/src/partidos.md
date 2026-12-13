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
import {meur, nf, pct, num, filas} from "./components/fmt.js";
const electoral = filas(await FileAttachment("data/partidos_subvencion_electoral.parquet").parquet());
const funcionamiento = filas(await FileAttachment("data/partidos_funcionamiento.parquet").parquet());
const dotaciones = filas(await FileAttachment("data/partidos_dotaciones.parquet").parquet());
const grupos = filas(await FileAttachment("data/partidos_grupos_parlamentarios.parquet").parquet());
const nifPartido = filas(await FileAttachment("data/partidos_grupos_nif_partido.parquet").parquet());
const proveedores = filas(await FileAttachment("data/partidos_proveedores_contratistas.parquet").parquet());
const deuda = filas(await FileAttachment("data/partidos_deuda.parquet").parquet());
const ciclo = filas(await FileAttachment("data/ciclo_electoral_resumen.parquet").parquet());
const cicloObras = filas(await FileAttachment("data/ciclo_electoral_obras.parquet").parquet());
const cicloFin = filas(await FileAttachment("data/ciclo_electoral_financiacion.parquet").parquet());
const transf = filas(await FileAttachment("data/partidos_transferencias_grupos.parquet").parquet());
const bancos = filas(await FileAttachment("data/partidos_bancos_acreedores.parquet").parquet());
const emergentes = filas(await FileAttachment("data/partidos_proveedores_cambio_gobierno.parquet").parquet());
const instrumentales = filas(await FileAttachment("data/partidos_instrumentales_comunicacion.parquet").parquet());
const eur = (d) => d == null ? "—" : meur(d);
const euros = (d) => d == null ? "—" : `${nf.format(Math.round(d))} €`;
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
${devolver.map((d) => htl.html`<div class="card"><h2>${d.formacion}: anticipo sin derecho a subvención</h2>
<span class="big">${euros(d.anticipo_a_devolver)}</span>
<p class="muted">Cobró ${euros(d.anticipo)} de anticipo y la subvención final es ${euros(d.subvencionable)}. La diferencia debe reintegrarse; la BDNS no registra el reintegro.</p></div>`)}
</div>

```js
display(Inputs.table(electoral, {
  columns: ["eleccion", "formacion", "escanos", "votos", "por_resultado", "gastos_declarados", "subvencionable", "anticipo", "concedido_bdns", "anticipo_a_devolver"],
  header: {eleccion: "Elección", formacion: "Formación", escanos: "Escaños", votos: "Votos", por_resultado: "Por resultado", gastos_declarados: "Gastos declarados", subvencionable: "Subvencionable", anticipo: "Anticipo", concedido_bdns: "Concedido (BDNS)", anticipo_a_devolver: "A devolver"},
  format: {eleccion: String, escanos: num, votos: num, por_resultado: euros, gastos_declarados: euros, subvencionable: euros, anticipo: euros, concedido_bdns: euros, anticipo_a_devolver: euros},
  sort: "eleccion", reverse: true, rows: 14, select: false
}));
```

En 2015, 2019 y 2023 la Sindicatura **no propuso reducir** ninguna subvención. En 2023, lo concedido a PP, PSOE,
Compromís y Vox coincide al euro con lo subvencionable.

## Subvención anual de funcionamiento

La Generalitat paga cada año a los partidos con representación en Les Corts una subvención de funcionamiento. Lo concedido
de 2024 a 2026 se explica con una fórmula de **${euros(funcionamiento[0]?.eur_escano)} por escaño y
${funcionamiento[0]?.eur_voto?.toFixed(2).replace(".", ",")} € por voto**; ningún partido se aparta de ella.

```js
display(Plot.plot({
  marginLeft: 60, height: 260, y: {label: "€", grid: true, tickFormat: (d) => meur(d)}, x: {label: null},
  color: {legend: true},
  marks: [Plot.barY(funcionamiento, Plot.groupX({y: "sum"}, {x: (d) => String(d.anio), y: "importe", fill: "partido", tip: true})), Plot.ruleY([0])]
}));
```

## Grupos parlamentarios de Les Corts

Cada grupo recibe una parte fija y otra por diputado. La Sindicatura revisa su justificación dentro del informe de las
cuentas de Les Corts.

```js
const corts = dotaciones.filter((d) => d.administracion === "CORTS");
display(Inputs.table(corts, {
  columns: ["ejercicio", "partido", "concejales", "importe", "importe_por_cargo"],
  header: {ejercicio: "Año", partido: "Grupo", concejales: "Diputados", importe: "Asignación", importe_por_cargo: "Por diputado"},
  format: {ejercicio: String, importe: euros, importe_por_cargo: euros},
  sort: "ejercicio", reverse: true, rows: 10, select: false
}));
display(Inputs.table(grupos, {
  columns: ["ejercicio", "grupo", "subvencion_total", "subvencion_no_justificada", "reintegros", "fecha_entrega_cuentas", "n_incidencias"],
  header: {ejercicio: "Año", grupo: "Grupo", subvencion_total: "Subvención", subvencion_no_justificada: "No justificada", reintegros: "Reintegros", fecha_entrega_cuentas: "Entrega de cuentas", n_incidencias: "Incidencias"},
  format: {ejercicio: String, subvencion_total: euros, subvencion_no_justificada: euros, reintegros: euros},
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
  format: {ejercicio: String, subvencion: euros, aportacion_partido: euros, cuota_al_partido: (d) => d == null ? "—" : pct.format(d)},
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
  columns: ["banco", "partido_acreedor", "deuda_max", "contratos_gobierno_partido", "importe_gobierno_partido", "contratos_otros", "importe_otros", "cuota_gobierno_partido", "cuota_referencia"],
  header: {banco: "Banco", partido_acreedor: "Partido deudor", deuda_max: "Deuda máx.", contratos_gobierno_partido: "Contratos con sus gobiernos", importe_gobierno_partido: "Importe", contratos_otros: "Con otros", importe_otros: "Importe otros", cuota_gobierno_partido: "Cuota con sus gobiernos", cuota_referencia: "Referencia"},
  format: {deuda_max: eur, importe_gobierno_partido: eur, importe_otros: eur, cuota_gobierno_partido: (d) => d == null ? "—" : pct.format(d), cuota_referencia: (d) => d == null ? "—" : pct.format(d)},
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
  header: {proveedor: "Proveedor", organo_nombre: "Órgano", cuota_base: "Cuota antes", cuota_estudio: "Cuota desde jul. 2023", importe_estudio: "Importe desde jul. 2023", n_reuniones: "Reuniones REGIA", primera_reunion: "Primera reunión", no_competitivos: "Contratos sin concurrencia tras reunión"},
  format: {cuota_base: (d) => pct.format(d), cuota_estudio: (d) => pct.format(d), importe_estudio: eur, primera_reunion: (d) => d == null ? "—" : new Date(d).toLocaleDateString("es-ES")},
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
  header: {ente: "Ente", proveedor: "Proveedor", contratos: "Contratos", menores: "Menores", max_menores_12m: "Menores en 12 meses (máx.)", importe: "Importe", cuota_en_ente: "Cuota en el ente", cuota_preelectoral: "Antes de elecciones"},
  format: {importe: eur, cuota_en_ente: (d) => pct.format(d), cuota_preelectoral: (d) => d == null ? "—" : pct.format(d)},
  rows: 12, select: false
}));
```

## Dotaciones a grupos municipales y provinciales

La ley permite a ayuntamientos y diputaciones dar una dotación a sus grupos políticos, que no puede pagar personal ni
bienes patrimoniales y debe justificarse. Solo publican el reparto por grupo València, la Diputación de Alicante y el
Ayuntamiento de Alicante; de la Diputación de Valencia solo consta el total.

```js
const locales = dotaciones.filter((d) => d.administracion !== "CORTS");
display(Inputs.table(locales, {
  columns: ["nombre_administracion", "ejercicio", "partido", "concejales", "importe", "importe_por_cargo", "reintegrado"],
  header: {nombre_administracion: "Administración", ejercicio: "Año", partido: "Grupo", concejales: "Cargos", importe: "Dotación", importe_por_cargo: "Por cargo", reintegrado: "Reintegrado"},
  format: {ejercicio: String, importe: euros, importe_por_cargo: euros, reintegrado: euros},
  sort: "ejercicio", reverse: true, rows: 10, select: false
}));
```

### Dotaciones pagadas al NIF del partido

El Tribunal de Cuentas pide que los grupos tengan NIF y cuenta propios, distintos de los del partido, para que la dotación
no acabe financiando al partido. Estas concesiones de ayuntamientos figuran en la BDNS con el **NIF del partido**:

```js
display(Inputs.table(nifPartido, {
  columns: ["concedente", "partido", "beneficiario", "concesiones", "importe", "desde", "hasta"],
  header: {concedente: "Ayuntamiento", partido: "Partido", beneficiario: "Beneficiario", concesiones: "Concesiones", importe: "Importe", desde: "Desde", hasta: "Hasta"},
  format: {importe: euros, desde: String, hasta: String}, rows: 10, select: false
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
  format: {importe: eur, desde: String, hasta: String}, rows: 12, select: false
}));
```

## Deuda bancaria de los partidos

Deuda con entidades de crédito al cierre de cada ejercicio, según las cuentas que publican los propios partidos (PP en
el ámbito estatal; Compromís, Ciudadanos y EUPV). Vox, Sumar, PSOE y Podemos impiden la descarga automática de sus webs.

```js
display(Inputs.table(deuda, {
  columns: ["partido", "entidad", "ejercicio", "deuda_entidades_credito"],
  header: {partido: "Partido", entidad: "Entidad", ejercicio: "Año", deuda_entidades_credito: "Deuda bancaria"},
  format: {ejercicio: String, deuda_entidades_credito: euros}, sort: "ejercicio", reverse: true, rows: 10, select: false
}));
```

## Gasto municipal antes de las elecciones locales

¿Concentran los ayuntamientos antes de las elecciones los contratos que dan visibilidad? Se compara la parte del gasto
anual de cada categoría adjudicada de diciembre a mayo en 2023 (elecciones del 28 de mayo) con los mismos meses de 2022,
2024, 2025 y 2026 (`docs/analisis/ciclo_electoral.md`).

```js
display(Inputs.table(ciclo, {
  columns: ["categoria", "ayuntamientos", "cuota_pre_2023", "cuota_pre_ref_media", "mediana_dif_pre", "pct_suben_pre", "p_wilcoxon_pre"],
  header: {categoria: "Categoría", ayuntamientos: "Ayuntamientos", cuota_pre_2023: "Dic.–may. 2023", cuota_pre_ref_media: "Otros años", mediana_dif_pre: "Mediana de la diferencia", pct_suben_pre: "Suben", p_wilcoxon_pre: "p"},
  format: {cuota_pre_2023: (d) => pct.format(d), cuota_pre_ref_media: (d) => pct.format(d), mediana_dif_pre: (d) => `${(d * 100).toFixed(1)} pp`, pct_suben_pre: (d) => pct.format(d), p_wilcoxon_pre: (d) => d == null ? "—" : d < 0.001 ? "< 0,001" : d.toFixed(3)},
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
  format: {categoria: (d) => FIN[d] ?? d, cuota_pre_2023: (d) => pct.format(d), cuota_pre_ref_media: (d) => pct.format(d), mediana_dif_pre: (d) => `${(d * 100).toFixed(1)} pp`, p_wilcoxon_pre: (d) => d == null ? "—" : d < 0.001 ? "< 0,001" : d.toFixed(3)},
  select: false
}));
```

Ayuntamientos con más obra visible adjudicada en esa ventana de lo habitual:

```js
display(Inputs.table(cicloObras, {
  columns: ["municipio", "importe", "cuota_pre", "cuota_pre_ref", "exceso_pre"],
  header: {municipio: "Municipio", importe: "Obra visible (jun. 22–may. 23)", cuota_pre: "Dic.–may.", cuota_pre_ref: "Otros años", exceso_pre: "Por encima de lo habitual"},
  format: {importe: eur, cuota_pre: (d) => pct.format(d), cuota_pre_ref: (d) => pct.format(d), exceso_pre: eur},
  rows: 10, select: false
}));
```

<div class="note" label="Fuentes">
Sindicatura de Comptes (contabilidades electorales de Les Corts, cuentas de Les Corts, grupos municipales), Tribunal de
Cuentas (vía BOE y Congreso), DOGV, Butlletí de Les Corts, webs de transparencia de los partidos y de València, la
Diputación de Alicante y el Ayuntamiento de Alicante, BDNS y PLACSP. Detalle en <code>docs/fuentes/financiacion_partidos.md</code>.
</div>
