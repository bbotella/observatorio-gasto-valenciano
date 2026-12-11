---
title: Ficha por entidad
toc: true
---

# Ficha por entidad

Todo lo que el observatorio sabe de un ayuntamiento o una diputación en una sola página: quién gobierna, cómo gasta,
qué contrata y con quién, qué alertas tiene y qué ha señalado su Intervención ante la Sindicatura.

<div class="warning" label="Cómo leer esta ficha">
Los indicadores señalan patrones que <strong>merecen revisión</strong>, no irregularidades. Las comparaciones
se hacen con municipios del mismo tramo de población. La validación con la Sindicatura muestra que las alertas sirven para
revisar contratos concretos, no para puntuar la gestión de un ayuntamiento (ver <a href="./metodologia">Metodología</a>).
</div>

<style>
.viz-root { --series-1: #257de0; --series-2: #f47230; --rule: #888888; }
@media (prefers-color-scheme: dark) {
  :root:where(:not([data-theme="light"])) .viz-root { --series-1: #338ced; --series-2: #e76624; --rule: #9c9c9c; }
}
</style>

```js
import {meur, nf, pct, pct1, fecha, num, filas, CAPITULOS} from "./components/fmt.js";
const entidades = filas(await FileAttachment("data/eell_entidades.parquet").parquet());
const gobierno = filas(await FileAttachment("data/gobierno_municipal.parquet").parquet());
const capitulos = filas(await FileAttachment("data/eell_capitulos.parquet").parquet());
const pares = filas(await FileAttachment("data/eell_pares.parquet").parquet());
const control = filas(await FileAttachment("data/control_interno.parquet").parquet());
const presAlertas = filas(await FileAttachment("data/presupuesto_alertas.parquet").parquet());
const contAnual = filas(await FileAttachment("data/entidad_contratos_anual.parquet").parquet());
const alertas = filas(await FileAttachment("data/entidad_alertas.parquet").parquet());
const adjud = filas(await FileAttachment("data/entidad_adjudicatarios.parquet").parquet());
const contAlerta = filas(await FileAttachment("data/entidad_contratos_alerta.parquet").parquet());
const subvGva = filas(await FileAttachment("data/entidad_subv_gva.parquet").parquet());
const fraccV = filas(await FileAttachment("data/entidad_fracc_vinculadas.parquet").parquet());
const indicadores = filas(await FileAttachment("data/indicadores.parquet").parquet());
const NOMBRE_IND = new Map(indicadores.map((d) => [d.indicador, d.descripcion]));
const DIPUTACIONES = [
  {codigo_ine: "DIP03", nombre: "Diputación de Alicante", provincia: "03"},
  {codigo_ine: "DIP12", nombre: "Diputación de Castellón", provincia: "12"},
  {codigo_ine: "DIP46", nombre: "Diputación de Valencia", provincia: "46"}
];
const PROV = {"03": "Alicante", "12": "Castellón", "46": "Valencia"};
const opciones = [...DIPUTACIONES, ...entidades.slice().sort((a, b) => a.nombre.localeCompare(b.nombre, "es"))];
const inicial = opciones.find((d) => d.codigo_ine === new URLSearchParams(location.search).get("ine")) ?? opciones.find((d) => d.codigo_ine === "46250");
```

```js
const sel = view(Inputs.search(opciones, {format: (n) => `${n.toLocaleString("es-ES")} entidades`, placeholder: "Buscar ayuntamiento o diputación…", columns: ["nombre"]}));
```

```js
const ent = view(Inputs.select(sel.length ? sel : opciones, {label: "Entidad", format: (d) => `${d.nombre}${d.poblacion ? ` (${nf.format(d.poblacion)} hab.)` : ""}`, value: (sel.length ? sel : opciones).includes(inicial) ? inicial : undefined}));
```

```js
const cod = ent.codigo_ine;
const esMunicipio = !cod.startsWith("DIP");
const gob = gobierno.find((d) => d.cod_ine === cod);
const ca = contAnual.filter((d) => d.administracion === cod);
const tot = {n: d3.sum(ca, (d) => d.n), importe: d3.sum(ca, (d) => d.importe), alertas: d3.sum(ca, (d) => d.n_con_alertas),
  unica: d3.sum(ca, (d) => d.n_oferta_unica), conOfertas: d3.sum(ca, (d) => d.n_con_ofertas), menores: d3.sum(ca.filter((d) => d.feed === "menores"), (d) => d.n)};
```

## ${ent.nombre}

<div class="grid grid-cols-4">
  <div class="card"><h2>${esMunicipio ? "Población" : "Provincia"}</h2><span class="big">${esMunicipio ? nf.format(ent.poblacion) : PROV[ent.provincia]}</span><p class="muted">${esMunicipio ? `${PROV[ent.provincia] ?? ""} · tramo ${ent.tramo?.slice(2) ?? "—"}` : "Diputación provincial"}</p></div>
  <div class="card"><h2>Alcaldía</h2><span class="big">${gob ? gob.partido_2023 : "—"}</span><p class="muted">${gob ? `En 2019: ${gob.partido_2019}${gob.mayoria_absoluta_2023 ? " · mayoría absoluta en 2023" : ""}` : "Ver página de contexto político"}</p></div>
  <div class="card"><h2>Contratos en PLACSP (2019–)</h2><span class="big">${num(tot.n)}</span><p class="muted">${meur(tot.importe)} adjudicados · ${tot.n ? pct.format(tot.menores / tot.n) : "—"} menores</p></div>
  <div class="card"><h2>Contratos con alguna alerta</h2><span class="big">${num(tot.alertas)}</span><p class="muted">${tot.n ? pct.format(tot.alertas / tot.n) : "—"} del total${tot.conOfertas ? ` · oferta única en el ${pct.format(tot.unica / tot.conOfertas)} de las licitaciones con dato` : ""}</p></div>
</div>

${esMunicipio && ent.afectado_dana ? htl.html`<div class="note" label="DANA">Municipio incluido en el listado oficial de afectados por la DANA de octubre de 2024 (Decreto 164/2024 y ampliaciones): desde 2024 su gasto y sus contratos de emergencia reflejan la reconstrucción.</div>` : ""}

## Contratación

```js
const porAnio = d3.rollups(ca, (v) => ({importe: d3.sum(v, (d) => d.importe), n: d3.sum(v, (d) => d.n), alertas: d3.sum(v, (d) => d.n_con_alertas)}), (d) => d.anio)
  .map(([anio, v]) => ({anio, ...v})).sort((a, b) => a.anio - b.anio);
const alertasEnt = alertas.filter((d) => d.administracion === cod).sort((a, b) => b.n - a.n)
  .map((d) => ({...d, nombre: NOMBRE_IND.get(d.indicador) ?? d.indicador}));
```

<div class="grid grid-cols-2">
<div class="card viz-root">

### Importe adjudicado por año

```js
display(porAnio.length ? resize((width) => Plot.plot({
  width, height: 240, marginLeft: 55,
  x: {label: null, tickFormat: "d", type: "band"},
  y: {label: "Millones de €", grid: true, tickFormat: (d) => nf.format(d / 1e6)},
  marks: [
    Plot.barY(porAnio, {x: "anio", y: "importe", fill: "var(--series-1)", rx2: 4, insetLeft: 10, insetRight: 10}),
    Plot.ruleY([0]),
    Plot.tip(porAnio, Plot.pointerX({x: "anio", y: "importe", title: (d) => `${d.anio}\n${meur(d.importe)} · ${num(d.n)} contratos\n${num(d.alertas)} con alguna alerta`}))
  ]
})) : htl.html`<p class="muted">Sin contratos en PLACSP.</p>`);
```

Hasta 2021 muchas entidades locales no publicaban sus contratos menores en PLACSP. ${new Date().getFullYear()} está incompleto.

</div>
<div class="card">

### Alertas por indicador

```js
display(alertasEnt.length ? Inputs.table(alertasEnt, {
  columns: ["nombre", "n"], header: {nombre: "Indicador", n: "Contratos"},
  format: {n: num}, width: {nombre: 290, n: 70}, rows: 10, select: false
}) : htl.html`<p class="muted">Ninguna alerta.</p>`);
```

</div>
</div>

<div class="grid grid-cols-2">
<div class="card">

### Principales adjudicatarios (2019–)

```js
display(Inputs.table(adjud.filter((d) => d.administracion === cod), {
  columns: ["adjudicatario", "contratos", "importe"], header: {adjudicatario: "Empresa", contratos: "Contratos", importe: "Importe"},
  format: {contratos: num, importe: meur}, sort: "importe", reverse: true, rows: 10, select: false, width: {adjudicatario: 175, contratos: 60, importe: 75}
}));
```

<p class="muted">Solo personas jurídicas.</p>

</div>
<div class="card">

### Contratos menores repartidos entre empresas vinculadas

```js
const fv = fraccV.filter((d) => d.administracion === cod);
display(fv.length ? Inputs.table(fv, {
  columns: ["tipo_contrato", "empresas", "contratos", "max_acumulado_12m"], header: {tipo_contrato: "Tipo", empresas: "Empresas del mismo grupo", contratos: "Contratos", max_acumulado_12m: "Máx. en 12 meses"},
  format: {contratos: num, max_acumulado_12m: meur}, rows: 8, select: false, width: {tipo_contrato: 70, empresas: 180, contratos: 60, max_acumulado_12m: 80}
}) : htl.html`<p class="muted">No se han detectado.</p>`);
```

<p class="muted">Empresas que comparten administrador en el BORME y que juntas superan en 12 meses el límite del contrato menor. Ver <a href="./indicadores">Indicadores</a>.</p>

</div>
</div>

<div class="card">

### Contratos con más alertas

```js
display(Inputs.table(contAlerta.filter((d) => d.administracion === cod), {
  columns: ["fecha", "objeto", "procedimiento", "adjudicatarios", "importe", "indicadores", "link"],
  header: {fecha: "Fecha", objeto: "Objeto", procedimiento: "Procedimiento", adjudicatarios: "Adjudicatario(s)", importe: "Importe", indicadores: "Alertas", link: "Ficha"},
  format: {fecha, importe: meur, adjudicatarios: (d) => d ?? "—", indicadores: (d) => (d ?? "").split(", ").map((i) => NOMBRE_IND.get(i)?.split(" (")[0] ?? i).join(" · "),
    link: (d) => d ? htl.html`<a href=${d} target=_blank rel=noopener>PLACSP ↗</a>` : "—"},
  width: {fecha: 85, objeto: 330, procedimiento: 110, adjudicatarios: 180, importe: 80, indicadores: 260, link: 75},
  rows: 12, select: false
}));
```

</div>

```js
const ce = esMunicipio ? capitulos.filter((d) => d.codigo_ine === cod) : [];
const ultimo = d3.max(ce.filter((d) => d.reconocido != null), (d) => d.anio);
const caps = ce.filter((d) => d.anio === ultimo).map((d) => {
  const r = pares.find((p) => p.tramo === ent.tramo && p.anio === ultimo && p.capitulo === d.capitulo);
  const ph = d.reconocido != null && d.poblacion ? d.reconocido / d.poblacion : null;
  return {capitulo: CAPITULOS[d.capitulo] ?? d.capitulo, reconocido: d.reconocido, por_hab: ph, mediana: r?.reconocido_med, p75: r?.reconocido_p75, ratio: ph != null && r?.reconocido_med ? ph / r.reconocido_med : null};
});
const ctl = control.filter((d) => d.codigo_ine === cod).sort((a, b) => b.ejercicio - a.ejercicio);
const pa = esMunicipio ? presAlertas.filter((d) => d.entidad_codigo === ent.entidad_codigo) : [];
const sg = subvGva.filter((d) => d.administracion === cod).sort((a, b) => a.anio - b.anio);
```

${esMunicipio ? htl.html`<h2 id="presupuesto">Presupuesto</h2>` : ""}

```js
if (esMunicipio) display(htl.html`<div>
<div class="card"><h3>Gasto por capítulos en ${ultimo ?? "—"} (obligaciones reconocidas)</h3>${caps.length ? Inputs.table(caps, {
  columns: ["capitulo", "reconocido", "por_hab", "mediana", "ratio"],
  header: {capitulo: "Capítulo", reconocido: "Gasto", por_hab: "€/hab.", mediana: "Mediana del tramo", ratio: "Veces la mediana"},
  format: {reconocido: meur, por_hab: (d) => d == null ? "—" : nf.format(Math.round(d)), mediana: (d) => d == null ? "—" : nf.format(Math.round(d)), ratio: (d) => d == null ? "—" : `${d.toFixed(1).replace(".", ",")}×`},
  select: false, rows: 9, width: {capitulo: 230}
}) : htl.html`<p class="muted">Sin liquidaciones publicadas.</p>`}</div>
<div class="card"><h3>Alertas presupuestarias</h3>${pa.length ? Inputs.table(pa, {
  columns: ["anio", "indicador", "valor", "umbral", "contexto"], header: {anio: "Año", indicador: "Indicador", valor: "Valor", umbral: "Umbral (p95 del tramo)", contexto: "Contexto"},
  format: {anio: String, valor: (d) => nf.format(Math.round(d)), umbral: (d) => d == null ? "—" : nf.format(Math.round(d)), contexto: (d) => d ?? "—"},
  select: false, rows: 8
}) : htl.html`<p class="muted">Ninguna: su gasto está dentro de lo habitual en su tramo de población.</p>`}</div>
</div>`);
```

${esMunicipio ? htl.html`<h2 id="control">Control interno y ayudas de la Generalitat</h2>` : ""}

```js
if (esMunicipio) display(htl.html`<div>
<div class="card"><h3>Lo que comunica su Intervención a la Sindicatura</h3>${ctl.length ? Inputs.table(ctl, {
  columns: ["ejercicio", "rinde", "aco", "n_aco", "importe_aco", "ofp", "n_ofp", "importe_ofp"],
  header: {ejercicio: "Ejercicio", rinde: "Rinde", aco: "Acuerdos contra reparos", n_aco: "Nº", importe_aco: "Importe", ofp: "Omisión de fiscalización", n_ofp: "Nº", importe_ofp: "Importe"},
  format: {ejercicio: String, rinde: (d) => d ? "Sí" : "No", aco: (d) => d ? "Sí" : "No", ofp: (d) => d ? "Sí" : "No", n_aco: (d) => d ?? "—", n_ofp: (d) => d ?? "—", importe_aco: meur, importe_ofp: meur},
  select: false, rows: 8
}) : htl.html`<p class="muted">Sin datos.</p>`}<p class="muted">Número e importe solo constan para los ayuntamientos que la Sindicatura revisa en detalle.</p></div>
<div class="card"><h3>Ayudas recibidas de la Generalitat (GVA Oberta)</h3>${sg.length ? Inputs.table(sg, {
  columns: ["anio", "n", "importe", "pagado"], header: {anio: "Año", n: "Concesiones", importe: "Concedido", pagado: "Pagado"},
  format: {anio: String, n: num, importe: meur, pagado: meur}, select: false, rows: 6
}) : htl.html`<p class="muted">Sin ayudas registradas.</p>`}</div>
</div>`);
```

Ver también: [Presupuestos](./presupuestos) · [Contratos](./contratos) · [Indicadores de riesgo](./indicadores) · [Contexto político](./cargos).
