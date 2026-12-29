---
title: Ficha por entidad
toc: true
---

# Ficha por entidad

Consulta el contexto político, el gasto y los contratos de cada ayuntamiento o diputación. Para los ayuntamientos también puedes comparar la deuda, los plazos de pago y las retribuciones con las de municipios similares.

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
import {leerParquet} from "./components/parquet.js";
import {meur, nf, pct, pct1, fecha, num, filas, CAPITULOS, ETIQUETA_IND, valorPresupuesto, tramoTexto} from "./components/fmt.js";
const entidades = filas(await leerParquet(FileAttachment("data/eell_entidades.parquet")));
import {ultimaAlcaldia, sigla} from "./components/legislaturas.js";
const gobierno = filas(await leerParquet(FileAttachment("data/alcaldias.parquet")));
const capitulos = filas(await leerParquet(FileAttachment("data/eell_capitulos.parquet")));
const pares = filas(await leerParquet(FileAttachment("data/eell_pares.parquet")));
const control = filas(await leerParquet(FileAttachment("data/control_interno.parquet")));
const presAlertas = filas(await leerParquet(FileAttachment("data/presupuesto_alertas.parquet")));
const contAnual = filas(await leerParquet(FileAttachment("data/entidad_contratos_anual.parquet")));
const cobertura = await FileAttachment("data/resumen.json").json();
const alertas = filas(await leerParquet(FileAttachment("data/entidad_alertas.parquet")));
const adjud = filas(await leerParquet(FileAttachment("data/entidad_adjudicatarios.parquet")));
const contAlerta = filas(await leerParquet(FileAttachment("data/entidad_contratos_alerta.parquet")));
const subvGva = filas(await leerParquet(FileAttachment("data/entidad_subv_gva.parquet")));
const fraccV = filas(await leerParquet(FileAttachment("data/entidad_fracc_vinculadas.parquet")));
const indicadores = filas(await leerParquet(FileAttachment("data/indicadores.parquet")));
const gobiernos = await FileAttachment("data/gobiernos.json").json();
const DIP_CLAVE = {"03": "alicante", "12": "castellon", "46": "valencia"};
const NOMBRE_IND = new Map(indicadores.map((d) => [d.indicador, d.descripcion]));
const corto = (i) => ETIQUETA_IND[i] ?? NOMBRE_IND.get(i)?.split(" (")[0] ?? i;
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
const gob = ultimaAlcaldia(gobierno, cod);
const presDip = esMunicipio ? null : (gobiernos.diputaciones[DIP_CLAVE[ent.provincia]] ?? []).find((d) => !d.hasta);
const ca = contAnual.filter((d) => d.administracion === cod);
const tot = {n: d3.sum(ca, (d) => d.n), importe: d3.sum(ca, (d) => d.importe), alertas: d3.sum(ca, (d) => d.n_con_alertas),
  unica: d3.sum(ca, (d) => d.n_oferta_unica), conOfertas: d3.sum(ca, (d) => d.n_con_ofertas), menores: d3.sum(ca.filter((d) => d.feed === "menores"), (d) => d.n)};
```

## ${ent.nombre}

<div class="grid grid-cols-4">
  <div class="card"><h2>${esMunicipio ? "Población" : "Provincia"}</h2><span class="big">${esMunicipio ? nf.format(ent.poblacion) : PROV[ent.provincia]}</span><p class="muted">${esMunicipio ? `Provincia de ${PROV[ent.provincia] ?? "—"} · se compara con municipios de ${tramoTexto(ent.tramo)}` : "Diputación provincial"}</p></div>
  ${esMunicipio ? htl.html`<div class="card"><h2>Alcaldía al inicio ${gob ? "de " + gob.anio : "del mandato"}</h2><span class="big">${gob ? sigla(gob) : "—"}</span><p class="muted">Puede haber cambios posteriores. <a href=${"./cargos?municipioEleccion=" + cod + "#alcaldias"}>Ver mandatos y actas</a></p></div>` : htl.html`<div class="card"><h2>Presidencia</h2><span class="big">${presDip?.partido ?? "—"}</span><p class="muted">${presDip?.gobierno ?? ""} · ver <a href="./cargos">Cargos y contexto político</a></p></div>`}
  <div class="card"><h2>Contratos publicados desde 2019</h2><span class="big">${num(tot.n)}</span><p class="muted">${meur(tot.importe)} adjudicados · ${tot.n ? pct.format(tot.menores / tot.n) : "—"} son contratos menores · Plataforma de Contratación del Sector Público</p></div>
  <div class="card"><h2>Contratos con alguna alerta</h2><span class="big">${num(tot.alertas)}</span><p class="muted">${tot.n ? pct.format(tot.alertas / tot.n) : "—"} del total${tot.conOfertas ? ` · una sola oferta en el ${pct.format(tot.unica / tot.conOfertas)} de las licitaciones con ese dato` : ""}</p></div>
</div>

${esMunicipio && ent.afectado_dana ? htl.html`<div class="note" label="DANA">Municipio incluido en el listado oficial de afectados por la DANA de octubre de 2024 (Decreto 164/2024 y ampliaciones): desde 2024 su gasto y sus contratos de emergencia reflejan la reconstrucción.</div>` : ""}

```js
import {resumenMunicipal} from "./components/cuentas.js";
import {situacion,provincial} from "./components/municipio.js";
import {direccion,receptor} from "./components/ui.js";
direccion({ine: cod});
display(esMunicipio ? await situacion(ent,capitulos) : await provincial(ent));
if (esMunicipio) display(await resumenMunicipal(cod));
```

## Contratación

```js
const porAnio = d3.rollups(ca, (v) => ({importe: d3.sum(v, (d) => d.importe), n: d3.sum(v, (d) => d.n), alertas: d3.sum(v, (d) => d.n_con_alertas)}), (d) => d.anio)
  .map(([anio, v]) => ({anio, ...v})).sort((a, b) => a.anio - b.anio);
const alertasEnt = alertas.filter((d) => d.administracion === cod).sort((a, b) => b.n - a.n)
  .map((d) => ({...d, nombre: corto(d.indicador), descripcion: NOMBRE_IND.get(d.indicador) ?? ""}));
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
})) : htl.html`<p class="muted">No hay contratos publicados en la Plataforma de Contratación.</p>`);
```

Hasta 2021 muchas entidades locales no publicaban sus contratos menores en la Plataforma de Contratación. La serie de la plataforma llega hasta el ${fecha(cobertura.placsp?.hasta)}.

</div>
<div class="card">

### Alertas por indicador

```js
display(alertasEnt.length ? Inputs.table(alertasEnt, {
  columns: ["nombre", "n"], header: {nombre: "Indicador", n: "Contratos"},
  format: {n: num}, width: {n: 80}, rows: 10, select: false
}) : htl.html`<p class="muted">Ninguna alerta.</p>`);
```

</div>
</div>

<div class="card">

### Principales adjudicatarios (desde 2019)

```js
const adjudLocal = adjud.filter((d) => d.administracion === cod);
display(Inputs.table(adjudLocal, {
  columns: ["adjudicatario", "contratos", "importe", "sin_importe"], header: {adjudicatario: "Empresa", sin_importe:"Sin importe", contratos: "Contratos", importe: "Importe"},
  format: {adjudicatario: (v,i,rows)=>rows[i]?.nif ? receptor(rows[i].nif,v):v, contratos: num, sin_importe:num, importe: meur}, sort: "importe", reverse: true, rows: 10, select: false, width: {contratos: 90, importe: 110}
}));
```

<p class="muted">Solo personas jurídicas. Los contratos sin un reparto verificable por lote cuentan en «Sin importe» y quedan fuera de la suma atribuida al adjudicatario.</p>

</div>
<div class="card">

### Contratos menores repartidos entre empresas vinculadas

```js
const fv = fraccV.filter((d) => d.administracion === cod);
display(fv.length ? Inputs.table(fv, {
  columns: ["tipo_contrato", "empresas", "contratos", "max_acumulado_12m"], header: {tipo_contrato: "Tipo de contrato", empresas: "Empresas del mismo grupo", contratos: "Contratos", max_acumulado_12m: "Suma máx. en 12 meses"},
  format: {contratos: num, max_acumulado_12m: meur}, rows: 8, select: false, width: {tipo_contrato: 110, contratos: 80, max_acumulado_12m: 170}
}) : htl.html`<p class="muted">No se han detectado.</p>`);
```

<p class="muted">Empresas que comparten administrador según el Registro Mercantil (BORME) y que, juntas, superan en 12 meses el límite del contrato menor aunque ninguna lo haga por separado. Ver <a href="./indicadores">Indicadores de riesgo</a>.</p>

</div>

<div class="card">

### Contratos con más alertas

```js
display(Inputs.table(contAlerta.filter((d) => d.administracion === cod), {
  columns: ["fecha", "objeto", "importe", "indicadores", "adjudicatarios", "procedimiento", "link"],
  header: {fecha: "Fecha", objeto: "Objeto", procedimiento: "Procedimiento", adjudicatarios: "Adjudicatario(s)", importe: "Importe", indicadores: "Alertas", link: "Ficha"},
  format: {fecha, importe: meur, adjudicatarios: (d) => d ?? "—", indicadores: (d) => (d ?? "").split(", ").map(corto).join(" · "),
    link: (d) => d ? htl.html`<a href=${d} target=_blank rel=noopener>PLACSP ↗</a>` : "—"},
  width: {fecha: 85, objeto: 300, procedimiento: 150, adjudicatarios: 200, importe: 90, indicadores: 300, link: 85},
  rows: 12, select: false
}));
```

</div>

```js
const ce = esMunicipio ? capitulos.filter((d) => d.codigo_ine === cod) : [];
const ultimo = d3.max(ce.filter((d) => d.reconocido != null), (d) => d.anio);
const caps = ce.filter((d) => d.anio === ultimo).map((d) => {
  const r = pares.find((p) => p.tramo === d.tramo && p.anio === ultimo && p.capitulo === d.capitulo);
  const ph = d.reconocido != null && d.poblacion ? d.reconocido / d.poblacion : null;
  return {capitulo: CAPITULOS[d.capitulo] ?? d.capitulo, reconocido: d.reconocido, por_hab: ph, mediana: r?.reconocido_med, p75: r?.reconocido_p75, ratio: ph != null && r?.reconocido_med ? ph / r.reconocido_med : null};
});
const ctl = control.filter((d) => d.codigo_ine === cod).sort((a, b) => b.ejercicio - a.ejercicio);
const pa = esMunicipio ? presAlertas.filter((d) => d.entidad_codigo === ent.entidad_codigo) : [];
const sg = subvGva.filter((d) => d.administracion === cod).sort((a, b) => a.anio - b.anio);
```

${esMunicipio ? htl.html`<h2 id="presupuesto">Presupuesto</h2>${(cobertura.eell?.ediciones??[]).filter(e=>e.avance&&ce.some(c=>c.anio===e.anio&&(e.tipo==="Liquidaciones"?c.reconocido:c.inicial)!=null)).map(e=>htl.html`<p class="muted">${e.tipo} de ${e.anio} · Avance provisional de Hacienda del ${fecha(e.avance)}</p>`)}` : ""}

```js
display(esMunicipio ? htl.html`<div>
<div class="card"><h3>Gasto ejecutado por capítulos en ${ultimo ?? "—"}</h3><p class="muted">Gasto ejecutado = obligaciones reconocidas en la liquidación del presupuesto. Se compara el gasto por habitante con la mediana de los municipios de ${tramoTexto(ce.find(d=>d.anio===ultimo)?.tramo)} (la mitad gasta más y la otra mitad menos).</p>${caps.length ? Inputs.table(caps, {
  columns: ["capitulo", "reconocido", "por_hab", "mediana", "ratio"],
  header: {capitulo: "Capítulo", reconocido: "Gasto", por_hab: "€ por habitante", mediana: "Mediana del tramo", ratio: "Frente a la mediana"},
  format: {reconocido: meur, por_hab: (d) => d == null ? "—" : `${nf.format(Math.round(d))} €`, mediana: (d) => d == null ? "—" : `${nf.format(Math.round(d))} €`, ratio: (d) => d == null ? "—" : `${d.toFixed(1).replace(".", ",")} veces`},
  select: false, rows: 10, width: {capitulo: 220, reconocido: 100, por_hab: 120, mediana: 140, ratio: 150}
}) : htl.html`<p class="muted">Sin liquidaciones publicadas.</p>`}</div>
<div class="card"><h3>Alertas presupuestarias</h3>${pa.length ? Inputs.table(pa, {
  columns: ["anio", "indicador", "valor", "umbral", "contexto"], header: {anio: "Año", indicador: "Indicador", valor: "Valor", umbral: "Umbral de alerta", contexto: "Contexto"},
  format: {anio: String, indicador: (d) => ETIQUETA_IND[d] ?? NOMBRE_IND.get(d) ?? d, valor: (d, i, data) => valorPresupuesto(data[i].indicador, d), umbral: (d, i, data) => valorPresupuesto(data[i].indicador, d), contexto: (d) => d === "dana" ? "Municipio afectado por la DANA" : "—"},
  select: false, rows: 8, width: {anio: 60, indicador: 340, valor: 110, umbral: 130}
}) : htl.html`<p class="muted">Sin alertas con los datos y criterios disponibles.</p>`}<p class="muted">El umbral de alerta es el valor que solo supera el 5 % de los municipios de su tramo ese año. Las subidas se miden frente al año anterior; las modificaciones de crédito, frente al presupuesto inicial.</p></div>
</div>` : document.createTextNode(""));
```

${esMunicipio ? htl.html`<h2 id="control">Control interno y ayudas de la Generalitat</h2>` : ""}

```js
display(esMunicipio ? htl.html`<div>
<div class="card"><h3>Lo que comunica su Intervención a la Sindicatura</h3>${ctl.length ? Inputs.table(ctl, {
  columns: ["ejercicio", "rinde", "aco", "n_aco", "importe_aco", "ofp", "n_ofp", "importe_ofp"],
  header: {ejercicio: "Año", rinde: "Informó", aco: "Pese a reparos", n_aco: "Cuántos", importe_aco: "Importe", ofp: "Sin fiscalización", n_ofp: "Cuántos", importe_ofp: "Importe"},
  format: {ejercicio: String, rinde: (d) => d ? "Sí" : "No", aco: (d) => d ? "Sí" : "No", ofp: (d) => d ? "Sí" : "No", n_aco: (d) => d == null ? "—" : num(d), n_ofp: (d) => d == null ? "—" : num(d), importe_aco: meur, importe_ofp: meur},
  select: false, rows: 8, width: {ejercicio: 55, rinde: 65, aco: 110, n_aco: 65, importe_aco: 85, ofp: 125, n_ofp: 65, importe_ofp: 85}
}) : htl.html`<p class="muted">Sin datos.</p>`}<p class="muted"><strong>Informó</strong>: remitió a la Sindicatura su información de control interno. <strong>Pese a reparos</strong>: acuerdos que siguieron adelante pese a la objeción (reparo) de la Intervención. <strong>Sin fiscalización</strong>: expedientes que se tramitaron sin el control previo obligatorio de la Intervención. Son datos que declara la propia entidad y no implican por sí mismos una irregularidad. Número e importe solo constan para los ayuntamientos que la Sindicatura revisa en detalle.</p></div>
<div class="card"><h3>Ayudas recibidas de la Generalitat</h3><p class="muted">Fuente: GVA Oberta, el portal de datos abiertos de la Generalitat.</p>${sg.length ? Inputs.table(sg, {
  columns: ["anio", "n", "importe", "pagado"], header: {anio: "Año", n: "Concesiones", importe: "Concedido", pagado: "Pagado"},
  format: {anio: String, n: num, importe: meur, pagado: meur}, select: false, rows: 6
}) : htl.html`<p class="muted">Sin ayudas registradas.</p>`}</div>
</div>` : document.createTextNode(""));
```

Ver también: [Presupuestos](./presupuestos) · [Contratos](./contratos) · [Indicadores de riesgo](./indicadores) · [Contexto político](./cargos).
