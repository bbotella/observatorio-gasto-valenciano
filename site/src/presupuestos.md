---
title: Presupuestos y gastos
toc: true
---

# Presupuestos y gastos

Cuánto presupuestan y cuánto gastan de verdad la Generalitat y los 542 ayuntamientos de la Comunitat Valenciana,
capítulo a capítulo, y qué dice la Sindicatura de Comptes de su control interno.

```js
import {leerParquet} from "./components/parquet.js";
import {div as bloqueEnlaces, links as relacionados, param, direccion} from "./components/ui.js";
display(bloqueEnlaces("ogv",relacionados(["./cuentas", "Cobertura municipal y cuentas anuales →"],["./tesoreria", "Pagos y caja fija →"],["./mapa", "Comparar ayuntamientos →"],["./servicios", "Coste efectivo de los servicios →"],["./local", "Cuentas mensuales de València →"])));
```

<style>
.viz-root { --series-1: #257de0; --series-2: #f47230; --rule: #888888; }
@media (prefers-color-scheme: dark) {
  :root:where(:not([data-theme="light"])) .viz-root { --series-1: #338ced; --series-2: #e76624; --rule: #9c9c9c; }
}
.viz-root .leyenda { display: flex; gap: 1.2rem; flex-wrap: wrap; font-size: 0.85rem; margin: 0.25rem 0 0.5rem; }
.viz-root .leyenda span::before { content: ""; display: inline-block; width: 10px; height: 10px; border-radius: 50%; margin-right: 6px; vertical-align: -1px; background: var(--c); }
</style>

```js
import {meur, nf, pct, pctOrDash, fecha, num, CAPITULOS, filas, ejeEur, MESES, ETIQUETA_IND, valorPresupuesto, tramoTexto} from "./components/fmt.js";
const gva = filas(await leerParquet(FileAttachment("data/gva_capitulos.parquet")));
const entidades = filas(await leerParquet(FileAttachment("data/eell_entidades.parquet")));
const caps = filas(await leerParquet(FileAttachment("data/eell_capitulos.parquet")));
const pares = filas(await leerParquet(FileAttachment("data/eell_pares.parquet")));
const alertas = filas(await leerParquet(FileAttachment("data/presupuesto_alertas.parquet")));
const control = filas(await leerParquet(FileAttachment("data/control_interno.parquet")));
const defs = filas(await leerParquet(FileAttachment("data/indicadores.parquet")));
const resumen = FileAttachment("data/resumen.json").json();
```

```js
const FASE = {inicial: "Presupuesto inicial", definitivo: "Créditos definitivos", reconocido: "Gasto ejecutado (obligaciones reconocidas)", pagado: "Pagado"};
const COLOR = {inicial: "var(--series-1)", reconocido: "var(--series-2)"};
const leyenda = (items) => htl.html`<div class="leyenda">${items.map(([t, c]) => htl.html`<span style="--c:${c}">${t}</span>`)}</div>`;
const descr = new Map(defs.map((d) => [d.indicador, d.descripcion]));
const TRAMO = tramoTexto;
const mesesGva = d3.rollup(gva, (v) => d3.max(v, (d) => Number(d.mes)), (d) => d.anio);
const ejerciciosGva = Array.from(mesesGva.keys()).sort(d3.descending);
const liquidaciones = [...new Set(gva.filter((d) => d.fuente === "sindicatura").map((d) => d.anio))].sort(d3.ascending);
const ejecuciones = ejerciciosGva.filter((a) => !liquidaciones.includes(a)).map((a) => a + " hasta " + MESES[mesesGva.get(a)]);
```

<div class="note" label="Fuentes y cobertura">
<strong>Generalitat</strong>. Las cifras cubren la Administración de la Generalitat, sin organismos autónomos.
${liquidaciones.length ? "La Sindicatura de Comptes aporta las cuentas cerradas de " + liquidaciones.join(", ") + "." : ""}
${ejecuciones.length ? "La ejecución mensual de NEFIS cubre el resto de ejercicios (" + ejecuciones.join(", ") + ")." : ""}
<strong>Ayuntamientos</strong>. El Ministerio de Hacienda publica presupuestos y liquidaciones para ${resumen.eell?.desde}–${resumen.eell?.hasta}. La última liquidación disponible es la de ${resumen.eell?.ultima_liquidacion}. <strong>Control interno</strong>: informes de la Sindicatura sobre
los ejercicios ${resumen.control_interno?.desde}–${resumen.control_interno?.hasta}. Importes en euros de cada año, sin corregir por la inflación.
<strong>Gasto ejecutado</strong> son las obligaciones reconocidas: lo que la administración se ha comprometido a pagar por bienes y servicios ya recibidos.
</div>

## Generalitat Valenciana

```js
const totGva = d3.rollups(gva.filter((d) => d.fase in COLOR), (v) => d3.sum(v, (d) => d.importe), (d) => d.anio, (d) => d.fase)
  .flatMap(([anio, fs]) => fs.map(([fase, importe]) => ({anio, fase, importe, mes: mesesGva.get(anio), parcial: mesesGva.get(anio) < 12})));
const ultimoCompleto = ejerciciosGva.find((a) => mesesGva.get(a) === 12) ?? ejerciciosGva[0];
```

<div class="grid grid-cols-2">
<div class="card viz-root">

### Presupuesto inicial y gasto ejecutado

```js
display(leyenda([[FASE.inicial, COLOR.inicial], ["Gasto ejecutado", COLOR.reconocido]]));
display(resize((width) => Plot.plot({width, 
  height: 300, marginLeft: 50, marginRight: 20,
  x: {label: null, tickFormat: "d", ticks: ejerciciosGva},
  y: {label: "Miles de millones de €", grid: true, zero: true, tickFormat: (d) => nf.format(d / 1e9)},
  marks: [
    Plot.ruleY([0]),
    Plot.lineY(totGva.filter((d) => !d.parcial || d.fase === "inicial"), {x: "anio", y: "importe", stroke: (d) => COLOR[d.fase], strokeWidth: 2}),
    Plot.dot(totGva, {x: "anio", y: "importe", fill: (d) => d.parcial && d.fase === "reconocido" ? "none" : COLOR[d.fase], stroke: (d) => COLOR[d.fase], r: 4}),
    Plot.text(totGva.filter((d) => d.parcial && d.fase === "reconocido"), {x: "anio", y: "importe", text: (d) => "hasta " + MESES[d.mes].slice(0, 3) + ".", dy: 14, fill: "currentColor", fontSize: 10}),
    Plot.tip(totGva, Plot.pointer({x: "anio", y: "importe", title: (d) => `${d.anio} · ${FASE[d.fase]}\n${meur(d.importe)}${d.parcial && d.fase === "reconocido" ? " (acumulado parcial)" : ""}`}))
  ]
})));
```

El gasto ejecutado supera al inicial cuando se aprueban modificaciones de crédito durante el año (por ejemplo, la DANA de 2024).

</div>
<div class="card viz-root">

### Por capítulo económico

```js
const anioGva = view(Inputs.select(ejerciciosGva, {label: "Año", value: ejerciciosGva.includes(Number(param("gva"))) ? Number(param("gva")) : ultimoCompleto, format: String}));
```

```js
direccion({gva: anioGva === ultimoCompleto ? null : anioGva});
const capGva = Object.keys(CAPITULOS).map((c) => {
  const f = (fase) => gva.find((d) => d.anio === anioGva && d.capitulo === c && d.fase === fase)?.importe ?? 0;
  return {capitulo: CAPITULOS[c], inicial: f("inicial"), definitivo: f("definitivo"), reconocido: f("reconocido"), pagado: f("pagado")};
}).filter((d) => d.inicial || d.reconocido);
display(leyenda([[FASE.inicial, COLOR.inicial], ["Gasto ejecutado", COLOR.reconocido]]));
display(resize((width) => Plot.plot({width, 
  height: 40 + capGva.length * 30, marginLeft: 210, marginRight: 20,
  x: {label: "Millones de €", grid: true, ticks: 6, tickFormat: (d) => nf.format(d / 1e6)},
  y: {label: null, domain: capGva.map((d) => d.capitulo)},
  marks: [
    Plot.ruleY(capGva, {y: "capitulo", x1: "inicial", x2: "reconocido", stroke: "var(--rule)"}),
    Plot.dot(capGva, {y: "capitulo", x: "inicial", fill: COLOR.inicial, r: 5}),
    Plot.dot(capGva, {y: "capitulo", x: "reconocido", fill: COLOR.reconocido, r: 5}),
    Plot.tip(capGva, Plot.pointerY({y: "capitulo", x: "reconocido", title: (d) => `${d.capitulo} · ${anioGva}\nInicial: ${meur(d.inicial)}\nDefinitivo: ${meur(d.definitivo)}\nEjecutado: ${meur(d.reconocido)}\nPagado: ${meur(d.pagado)}`}))
  ]
})));
```

</div>
</div>

```js
const tablaGva = Object.keys(CAPITULOS).flatMap((c) => ejerciciosGva.map((anio) => {
  const f = (fase) => gva.find((d) => d.anio === anio && d.capitulo === c && d.fase === fase)?.importe;
  return {anio, capitulo: CAPITULOS[c], inicial: f("inicial"), definitivo: f("definitivo"), reconocido: f("reconocido"),
    desviacion: f("inicial") ? f("reconocido") / f("inicial") - 1 : null, ejecucion: f("definitivo") ? f("reconocido") / f("definitivo") : null};
})).filter((d) => d.inicial != null || d.reconocido != null);
```

<details>
<summary>Tabla completa de la Generalitat por año y capítulo</summary>

```js
display(Inputs.table(tablaGva, {
  columns: ["anio", "capitulo", "inicial", "definitivo", "reconocido", "desviacion", "ejecucion"],
  header: {anio: "Año", capitulo: "Capítulo", inicial: "Inicial", definitivo: "Definitivo", reconocido: "Ejecutado", desviacion: "Ejecutado vs inicial", ejecucion: "Grado de ejecución"},
  format: {anio: (d) => String(d), inicial: meur, definitivo: meur, reconocido: meur, desviacion: (d) => d == null ? "—" : `${d > 0 ? "+" : ""}${pct.format(d)}`, ejecucion: pctOrDash},
  width: {anio: 60, capitulo: 260, inicial: 100, definitivo: 100, reconocido: 100, desviacion: 140, ejecucion: 130},
  sort: "anio", reverse: true, rows: 12, select: false
}));
```

</details>

## Explorador municipal

```js
const provisionales=(resumen.eell?.ediciones??[]).filter(f=>f.avance);
if(provisionales.length) display(htl.html`<div class="note" label="Avances de Hacienda">
  ${provisionales.map(f=>htl.html`<div><a target="_blank" rel="noopener" href=${f.url}>${f.tipo} de ${f.anio} ↗</a> · ${num(f.municipios)} ayuntamientos con datos · Avance de ${fecha(f.avance)}</div>`)}
  Las cifras son provisionales. El dato definitivo sustituirá al avance. Los municipios sin información se quedan en blanco.</div>`);
```

```js
const opciones = new Map(entidades.map((d) => [`${d.nombre} (${d.provincia === "03" ? "Alicante" : d.provincia === "12" ? "Castellón" : "Valencia"})`, d.codigo_ine]));
const ine = view(Inputs.select(opciones, {label: "Ayuntamiento", value: entidades.find(d => d.codigo_ine === param("ine"))?.codigo_ine ?? "46250"}));
```

```js
const ent = entidades.find((d) => d.codigo_ine === ine);
const misCaps = caps.filter((d) => d.codigo_ine === ine);
const anios = [...new Set(misCaps.map((d) => d.anio))].sort();
const porAnio = anios.map((anio) => {
  const v = misCaps.filter((d) => d.anio === anio);
  const s = (k) => v.some((d) => d[k] != null) ? d3.sum(v, (d) => d[k]) : null;
  return {anio, inicial: s("inicial"), definitivo: s("definitivo"), reconocido: s("reconocido"), poblacion: v[0]?.poblacion, tramo: v[0]?.tramo};
});
const ultimaLiq = d3.max(porAnio.filter((d) => d.reconocido != null), (d) => d.anio);
const ultimaEjecucion = porAnio.find(d => d.anio === ultimaLiq);
const misAlertas = alertas.filter((d) => d.entidad_codigo === ent?.entidad_codigo);
const miControl = control.filter((d) => d.codigo_ine === ine);
```

<div class="grid grid-cols-4">
  <div class="card"><h2>Población</h2><span class="big">${num(ent?.poblacion)}</span><p class="muted">Tramo más reciente de ${TRAMO(ent?.tramo)}</p></div>
  <div class="card"><h2>Gasto ejecutado ${ultimaLiq ?? ""}</h2><span class="big">${meur(ultimaEjecucion?.reconocido)}</span><p class="muted">${ultimaEjecucion?.poblacion ? num(Math.round(ultimaEjecucion.reconocido / ultimaEjecucion.poblacion))+" € por habitante" : "Sin dato por habitante"}</p></div>
  <div class="card"><h2>Alertas presupuestarias</h2><span class="big">${misAlertas.length}</span><p class="muted">${anios[0] ?? "—"}–${ultimaLiq ?? "—"}, frente a municipios de su tamaño</p></div>
  <div class="card"><h2>Afectado por la DANA</h2><span class="big">${ent?.afectado_dana ? "Sí" : "No"}</span><p class="muted">Desde 2024 los municipios afectados quedan fuera del cálculo del umbral de alerta</p></div>
</div>

<div class="grid grid-cols-2">
<div class="card viz-root">

### Presupuesto inicial y gasto ejecutado

```js
const serieMun = porAnio.flatMap((d) => ["inicial", "reconocido"].filter((f) => d[f] != null).map((fase) => ({anio: d.anio, fase, importe: d[fase]})));
display(leyenda([[FASE.inicial, COLOR.inicial], ["Gasto ejecutado", COLOR.reconocido]]));
display(resize((width) => Plot.plot({width, 
  height: 280, marginLeft: 60,
  x: {label: null, tickFormat: "d", ticks: anios},
  y: {label: "Euros", grid: true, zero: true, tickFormat: ejeEur},
  marks: [
    Plot.ruleY([0]),
    Plot.lineY(serieMun, {x: "anio", y: "importe", stroke: (d) => COLOR[d.fase], z: "fase", strokeWidth: 2}),
    Plot.dot(serieMun, {x: "anio", y: "importe", fill: (d) => COLOR[d.fase], r: 4}),
    Plot.tip(serieMun, Plot.pointer({x: "anio", y: "importe", title: (d) => `${d.anio} · ${FASE[d.fase]}\n${meur(d.importe)}`}))
  ]
})));
```

</div>
<div class="card viz-root">

### Gasto por habitante frente a municipios de su tamaño

```js
const capSel = view(Inputs.select(new Map([["Total", "total"], ...Object.entries(CAPITULOS).map(([k, v]) => [v, k])]), {label: "Capítulo"}));
```

```js
const pcMun = porAnio.filter((d) => d.poblacion > 0).map((d) => {
  const v = capSel === "total" ? d.reconocido : misCaps.find((c) => c.anio === d.anio && c.capitulo === capSel)?.reconocido;
  return {anio: d.anio, valor: v == null ? null : v / d.poblacion};
}).filter((d) => d.valor != null);
const porTramo = new Map(porAnio.map(d => [d.anio, d.tramo]));
const ref = pares.filter((d) => d.tramo === porTramo.get(d.anio) && d.capitulo === capSel && d.reconocido_med != null);
display(leyenda([[ent?.nombre ?? "Municipio", "var(--series-1)"], [`Mediana del tramo de población de cada año (la banda gris recoge la mitad central)`, "var(--rule)"]]));
display(resize((width) => Plot.plot({width, 
  height: 250, marginLeft: 60,
  x: {label: null, tickFormat: "d", ticks: anios.filter((a) => a <= ultimaLiq)},
  y: {label: "€ por habitante (gasto ejecutado)", grid: true, zero: true, tickFormat: (d) => nf.format(d)},
  marks: [
    Plot.areaY(ref, {x: "anio", y1: "reconocido_p25", y2: "reconocido_p75", fill: "var(--rule)", fillOpacity: 0.18}),
    Plot.lineY(ref, {x: "anio", y: "reconocido_med", stroke: "var(--rule)", strokeDasharray: "4,3", strokeWidth: 1.5}),
    Plot.lineY(pcMun, {x: "anio", y: "valor", stroke: "var(--series-1)", strokeWidth: 2}),
    Plot.dot(pcMun, {x: "anio", y: "valor", fill: "var(--series-1)", r: 4}),
    Plot.ruleY([0]),
    Plot.tip(pcMun, Plot.pointerX({x: "anio", y: "valor", title: (d) => {
      const r = ref.find((x) => x.anio === d.anio);
      return `${d.anio}\n${ent?.nombre}: ${nf.format(Math.round(d.valor))} €/hab.\nMediana de su tramo: ${r ? nf.format(Math.round(r.reconocido_med)) : "—"} €/hab. (${r?.n ?? 0} municipios)`;
    }}))
  ]
})));
```

</div>
</div>

<div class="card viz-root">

### Capítulos de ${ent?.nombre}

```js
const anioMun = view(Inputs.select(anios.slice().reverse(), {label: "Año", value: anios.includes(Number(param("anio"))) ? Number(param("anio")) : ultimaLiq ?? anios.at(-1), format: String}));
```

```js
direccion({ine,anio:anioMun});
const capMun = Object.keys(CAPITULOS).map((c) => {
  const d = misCaps.find((x) => x.anio === anioMun && x.capitulo === c) ?? {};
  return {capitulo: CAPITULOS[c], inicial: d.inicial ?? null, definitivo: d.definitivo ?? null, reconocido: d.reconocido ?? null};
}).filter(d => d.inicial != null || d.reconocido != null || d.definitivo != null);
display(leyenda(["inicial", "reconocido"].filter(k => capMun.some(d => d[k] != null)).map(k => [k==="inicial" ? FASE.inicial : "Gasto ejecutado", COLOR[k]])));
display(resize((width) => Plot.plot({width,
  height: 40 + capMun.length * 30, marginLeft: 210, marginRight: 30,
  x: {label: "Euros", grid: true, tickFormat: ejeEur},
  y: {label: null, domain: capMun.map((d) => d.capitulo)},
  marks: [
    Plot.ruleY(capMun.filter((d) => d.inicial != null && d.reconocido != null), {y: "capitulo", x1: "inicial", x2: "reconocido", stroke: "var(--rule)"}),
    Plot.dot(capMun.filter((d) => d.inicial != null), {y: "capitulo", x: "inicial", fill: COLOR.inicial, r: 5}),
    Plot.dot(capMun.filter((d) => d.reconocido != null), {y: "capitulo", x: "reconocido", fill: COLOR.reconocido, r: 5}),
    Plot.tip(capMun, Plot.pointerY({y: "capitulo", x: (d) => d.reconocido ?? d.inicial, title: (d) => `${d.capitulo} · ${anioMun}\nInicial: ${meur(d.inicial)}\nDefinitivo: ${meur(d.definitivo)}\nEjecutado: ${meur(d.reconocido)}`}))
  ]
})));
```

```js
const ejercicioMun=porAnio.find(d=>d.anio===anioMun);
if(ejercicioMun) {
  const aviso=provisionales.filter(p=>p.anio===anioMun && (p.tipo==="Presupuestos"?ejercicioMun.inicial:ejercicioMun.reconocido)!=null);
  display(htl.html`<p class="muted">${ent.nombre} · ${anioMun} · Inicial ${meur(ejercicioMun.inicial)} · Ejecutado ${meur(ejercicioMun.reconocido)}${ejercicioMun.reconocido==null?" · Sin liquidación publicada para este municipio.":""} ${aviso.map(p=>htl.html`<span> ${p.tipo} en avance provisional del ${fecha(p.avance)}.</span>`)}</p>`);
  display(bloqueEnlaces("ogv", relacionados(["./cuentas?vista=municipio&ine="+ine,"Comparar sus cuentas →"],["./entidad?ine="+ine,"Ficha de "+ent.nombre+" →"],["./mapa?ine="+ine,"Comparar en el mapa →"])));
} else display(htl.html`<p class="muted">Sin datos para el ejercicio elegido.</p>`);
```

</div>

<div class="card">

### Alertas presupuestarias de ${ent?.nombre}

```js
display(misAlertas.length ? Inputs.table(misAlertas, {
  columns: ["anio", "indicador", "valor", "umbral", "contexto"],
  header: {anio: "Año", indicador: "Indicador", valor: "Valor", umbral: "Umbral de alerta", contexto: "Contexto"},
  format: {anio: String, indicador: (d) => ETIQUETA_IND[d] ?? descr.get(d) ?? d, valor: (d, i, data) => valorPresupuesto(data[i].indicador, d), umbral: (d, i, data) => valorPresupuesto(data[i].indicador, d), contexto: (d) => d === "dana" ? "DANA" : ""},
  width: {anio: 50, indicador: 260, valor: 90, umbral: 110, contexto: 60}, sort: "anio", reverse: true, select: false
}) : htl.html`<p class="muted">Sin alertas para este ayuntamiento.</p>`);
```

Las subidas expresan el cambio porcentual frente al año anterior. Las modificaciones de crédito comparan el presupuesto definitivo con el inicial. El gasto por habitante se mide en euros. El **umbral de alerta** es el percentil 95 de los municipios del mismo tramo de población y ejercicio, con un mínimo de 20 observaciones. Desde 2024 se calcula sin los municipios afectados por la DANA. Las medianas de los gráficos sí incluyen a todo el grupo con datos.

</div>
<div class="card">

### Control interno (Sindicatura de Comptes)

```js
const si = (v) => v == null ? "—" : v ? "Sí" : "No";
display(miControl.length ? Inputs.table(miControl, {
  columns: ["ejercicio", "rinde", "en_plazo", "aco", "ofp", "ai", "fuente_url"],
  header: {ejercicio: "Ejercicio", rinde: "Informó", en_plazo: "En plazo", aco: "Gastos pese a reparos", ofp: "Sin fiscalización previa", ai: "Anomalías en ingresos", fuente_url: "Informe"},
  format: {ejercicio: String, rinde: si, en_plazo: si, aco: si, ofp: si, ai: si, fuente_url: (d) => d ? htl.html`<a href=${d} target=_blank rel=noopener>PDF ↗</a>` : "—"},
  width: {ejercicio: 70, rinde: 60, en_plazo: 70, aco: 150, ofp: 160, ai: 150, fuente_url: 70}, sort: "ejercicio", reverse: true, select: false
}) : htl.html`<p class="muted">Sin datos de la Sindicatura para este ayuntamiento.</p>`);
```

**Gastos pese a reparos** (acuerdos contrarios a reparos): se gastó pese a la objeción formal (reparo) del interventor.
**Sin fiscalización previa** (omisión de la fiscalización previa): expedientes tramitados sin el control previo obligatorio de la Intervención.
**Informó**: remitió a la Sindicatura su información de control interno.
Son datos que la propia entidad declara; no implican por sí mismos una irregularidad.

</div>

## Panorama de la Comunitat

<div class="card viz-root">

### Ayuntamientos con señales de control interno, por ejercicio

```js
const ejercicios = d3.groups(control, (d) => d.ejercicio).map(([ejercicio, v]) => {
  const rinden = v.filter((d) => d.rinde);
  return [
    {ejercicio, señal: "Gastos pese a reparos", valor: d3.mean(rinden, (d) => d.aco ? 1 : 0), n: d3.sum(rinden, (d) => d.aco ? 1 : 0), base: rinden.length},
    {ejercicio, señal: "Sin fiscalización previa", valor: d3.mean(rinden, (d) => d.ofp ? 1 : 0), n: d3.sum(rinden, (d) => d.ofp ? 1 : 0), base: rinden.length},
    {ejercicio, señal: "No informan", valor: v.filter((d) => d.rinde === false).length / v.length, n: v.filter((d) => d.rinde === false).length, base: v.length}
  ];
}).flat();
display(resize((width) => Plot.plot({width, 
  height: 230, marginLeft: 45,
  fx: {label: null, domain: ["Gastos pese a reparos", "Sin fiscalización previa", "No informan"]},
  x: {label: null, tickFormat: (d) => `'${String(d).slice(2)}`},
  y: {label: "% de ayuntamientos", grid: true, tickFormat: (d) => pct.format(d)},
  marks: [
    Plot.barY(ejercicios, {fx: "señal", x: "ejercicio", y: "valor", fill: "var(--series-1)", rx2: 3, inset: 2}),
    Plot.ruleY([0]),
    Plot.tip(ejercicios, Plot.pointer({fx: "señal", x: "ejercicio", y: "valor", title: (d) => `${{"Gastos pese a reparos": "Con acuerdos contrarios a reparos", "Sin fiscalización previa": "Con omisión de la fiscalización previa", "No informan": "No remitieron la información"}[d.señal]}\nEjercicio ${d.ejercicio}: ${pct.format(d.valor)} (${nf.format(d.n)} de ${nf.format(d.base)})`}))
  ]
})));
```

«Gastos pese a reparos» y «Sin fiscalización previa»: porcentaje de los ayuntamientos que informaron que comunicaron al menos un caso ese año. «No informan»: porcentaje de ayuntamientos que no remitieron su información de control interno; esa lista solo existe desde el ejercicio 2019.

</div>

<div class="card">

### Todas las alertas presupuestarias

Ayuntamientos cuyo indicador está en el 5 % más alto de los municipios de su tamaño ese año. Desde 2024, los municipios afectados por la DANA se comparan aparte (contexto «DANA»).

```js
const busquedaAl = view(Inputs.search(alertas, {format: (n) => `${n.toLocaleString("es-ES")} resultados`, placeholder: "Buscar municipio…", columns: ["entidad_nombre"]}));
```

```js
display(Inputs.table(busquedaAl, {
  columns: ["entidad_nombre", "anio", "indicador", "valor", "umbral", "contexto", "provincia", "poblacion"],
  header: {entidad_nombre: "Municipio", provincia: "Provincia", poblacion: "Población", anio: "Año", indicador: "Indicador", valor: "Valor", umbral: "Umbral de alerta", contexto: "Contexto"},
  format: {anio: String, poblacion: num, indicador: (d) => ETIQUETA_IND[d] ?? descr.get(d) ?? d, valor: (d, i, data) => valorPresupuesto(data[i].indicador, d), umbral: (d, i, data) => valorPresupuesto(data[i].indicador, d), contexto: (d) => d === "dana" ? "DANA" : "", provincia: (d) => ({"03": "Alicante", "12": "Castellón", "46": "Valencia"})[d] ?? d},
  width: {entidad_nombre: 150, provincia: 80, poblacion: 80, anio: 50, indicador: 260, valor: 90, umbral: 110, contexto: 70},
  sort: "anio", reverse: true, rows: 15, select: false
}));
```

</div>

Ver también: [Indicadores de riesgo](./indicadores) · [Metodología y fuentes](./metodologia).
