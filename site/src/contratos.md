---
title: Contratos
toc: true
---

# Contratos públicos

Consulta los expedientes, los procedimientos y los importes adjudicados por la Generalitat, las diputaciones y los ayuntamientos de la Comunitat Valenciana.

```js
import {leerParquet} from "./components/parquet.js";
import {div as bloqueEnlaces, links as relacionados} from "./components/ui.js";
display(bloqueEnlaces("ogv",relacionados(["#recursos", "Recursos ante el TACRC →"],["./explorar", "Buscar un expediente →"],["./local?vista=organos", "Perfiles del contratante →"],["./local?vista=encargos", "Encargos a medios propios →"],["#encomiendas", "Encomiendas de gestión →"],["./local?vista=consultas", "Consultas de mercado →"],["./contraste?vista=registros", "Contrastar registros →"])));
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
import {adjudicatario, param, direccion} from "./components/ui.js";
import {meur, nf, pct, pct1, fecha, num, filas, aniosDisponibles, periodoAnual} from "./components/fmt.js";
const anual = filas(await leerParquet(FileAttachment("data/contratos_anual.parquet")));
const adjudicatarios = filas(await leerParquet(FileAttachment("data/contratos_adjudicatarios.parquet")));
const grandes = filas(await leerParquet(FileAttachment("data/contratos_grandes.parquet")));
const ted = filas(await leerParquet(FileAttachment("data/ted_anual.parquet")));
const resumen = await FileAttachment("data/resumen.json").json();
const saraResumen = filas(await leerParquet(FileAttachment("data/sara_ted_resumen.parquet")));
const saraSinTed = filas(await leerParquet(FileAttachment("data/sara_sin_ted.parquet")));
const regconResumen = filas(await leerParquet(FileAttachment("data/regcon_placsp_resumen.parquet")));
const regconSin = filas(await leerParquet(FileAttachment("data/regcon_sin_placsp.parquet")));
const encargos = filas(await leerParquet(FileAttachment("data/encargos.parquet")));
const otrasEL = filas(await leerParquet(FileAttachment("data/otras_entidades_locales.parquet")));
const leyenda = (items) => htl.html`<div class="leyenda">${items.map(([t, c]) => htl.html`<span style="--c:${c}">${t}</span>`)}</div>`;
const AMBITO = {autonomica: "Generalitat y sector público autonómico", local: "Entidades locales", estatal_en_cv: "Órganos estatales en la CV"};
const PROCS = ["Abierto", "Abierto simplificado", "Restringido", "Negociado sin publicidad", "Derivado de acuerdo marco", "Contrato menor", "Otros", "Sin informar"];
```

<div class="note" label="Fuentes y cobertura">
<strong>Registro Oficial de Contratos de la Generalitat</strong> (dadesobertes.gva.es): contratos de la Generalitat y su sector público,
incluidos los menores, del ${fecha(resumen.regcon?.desde)} al ${fecha(resumen.regcon?.hasta)} (${num(resumen.regcon?.n)} contratos).
<strong>Plataforma de Contratación del Sector Público (PLACSP)</strong>: todas las administraciones con sede en la CV (también ayuntamientos y diputaciones),
${num(resumen.placsp?.n)} contratos del ${fecha(resumen.placsp?.desde)} al ${fecha(resumen.placsp?.hasta)}. Hasta 2021 muchas entidades locales no publicaban aún sus contratos menores en PLACSP, así que el crecimiento de 2019–2021 es en parte de cobertura.
<strong>TED</strong> (Diario Oficial de la UE): anuncios de contratos por encima de los umbrales europeos, ${fecha(resumen.ted?.desde)}–${fecha(resumen.ted?.hasta)}.
Importes de adjudicación sin IVA. Las referencias a artículos de la «LCSP» remiten a la Ley 9/2017, de Contratos del Sector Público.
</div>

```js
const fuente = view(Inputs.radio(new Map([
  [`Registro de la Generalitat (${periodoAnual(anual.filter((d) => d.fuente === "gva"))})`, "gva"],
  [`PLACSP: todas las administraciones (${periodoAnual(anual.filter((d) => d.fuente === "placsp"))})`, "placsp"]
]), {label: "Fuente", value: param("fuente") === "placsp" || (!param("fuente") && param("ambito")) ? "placsp" : "gva"}));
```

```js
const ambitos = [...new Set(anual.filter((d) => d.fuente === fuente).map((d) => d.ambito))];
const ambito = view(Inputs.select(new Map(ambitos.length > 1
  ? [["Todas", null], ...ambitos.map((a) => [AMBITO[a] ?? a, a])]
  : [[AMBITO[ambitos[0]] ?? ambitos[0], null]]), {
  label: "Administración", disabled: ambitos.length < 2,
  value: ambitos.length > 1 && ambitos.includes(param("ambito")) ? param("ambito") : null
}));
```

```js
const serieElegida = anual.filter((d) => d.fuente === fuente && (!ambito || d.ambito === ambito));
const disponibles = aniosDisponibles(serieElegida);
const ejercicio = view(Inputs.select([null, ...disponibles], {
  label: "Año", value: disponibles.find(a => String(a) === param("anio")) ?? null,
  format: (a) => a == null ? "Todos" : String(a)
}));
```

```js
direccion({fuente, ambito, anio:ejercicio});
const datos = serieElegida.filter(d => ejercicio == null || d.anio === ejercicio);
const alcance = [ejercicio ?? "Todos los años", ambito ? AMBITO[ambito] : fuente === "gva" ? "Registro de la Generalitat" : "Todas las administraciones"].join(" · ");
const porAnio = d3.rollups(datos, (v) => ({n: d3.sum(v, (d) => d.n), importe: d3.sum(v, (d) => d.importe), importe_dana: d3.sum(v, (d) => d.importe_dana ?? 0), n_menores: d3.sum(v.filter((d) => d.procedimiento === "Contrato menor"), (d) => d.n)}), (d) => d.anio)
  .map(([anio, v]) => ({anio, ...v})).sort((a, b) => a.anio - b.anio);
const total = {n: d3.sum(porAnio, (d) => d.n), importe: d3.sum(porAnio, (d) => d.importe)};
const nombreFuente = fuente === "gva" ? resumen.regcon : resumen.placsp;
```

<div class="grid grid-cols-3">
  <div class="card"><h2>Expedientes</h2><span class="big">${num(total.n)}</span><p class="muted">${alcance}</p></div>
  <div class="card"><h2>Importe adjudicado</h2><span class="big">${meur(total.importe)}</span><p class="muted">Sin IVA</p></div>
  <div class="card"><h2>Contratos menores</h2><span class="big">${pct.format(d3.sum(porAnio, (d) => d.n_menores) / total.n)}</span><p class="muted">del número de expedientes</p></div>
</div>

<div class="card viz-root">

## Importe adjudicado por año

```js
const conDana = fuente === "gva";
if (conDana) display(leyenda([["Otros contratos", "var(--series-1)"], ["Contratos vinculados a la DANA", "var(--series-2)"]]));
const barras = porAnio.flatMap((d) => conDana
  ? [{anio: d.anio, parte: "Resto", importe: d.importe - d.importe_dana, d}, {anio: d.anio, parte: "DANA", importe: d.importe_dana, d}]
  : [{anio: d.anio, parte: "Total", importe: d.importe, d}]);
display(resize((width) => Plot.plot({
  width, height: 300, marginLeft: 60,
  x: {label: null, tickFormat: "d"},
  y: {label: "Millones de € (sin IVA)", grid: true, tickFormat: (d) => nf.format(d / 1e6)},
  color: {domain: ["Resto", "DANA", "Total"], range: ["var(--series-1)", "var(--series-2)", "var(--series-1)"]},
  marks: [
    Plot.barY(barras, {x: "anio", y: "importe", fill: "parte", insetLeft: 4, insetRight: 4}),
    Plot.ruleY([0]),
    Plot.tip(barras, Plot.pointerX({x: "anio", y: "importe", title: (b) => `${b.anio}\n${nf.format(b.d.n)} contratos · ${meur(b.d.importe)}${conDana ? `\nDANA: ${meur(b.d.importe_dana)}` : ""}`}))
  ]
})));
```

<p class="muted">${fuente === "gva" ? "Se toma la primera fecha válida de adjudicación. Si falta, se usa la fecha de formalización o el año de inscripción." : "Se toma la fecha de adjudicación o, en su defecto, la primera disponible entre formalización, publicación y actualización. PLACSP incluye expedientes en curso."} El importe adjudicado sin IVA se cuenta una sola vez cuando consta, también en los plurianuales. La serie de esta fuente llega hasta el ${fecha(nombreFuente?.hasta)}.${fuente === "placsp" ? " En PLACSP, el aumento de 2019 a 2021 se debe en parte a que más entidades locales empezaron a publicar allí sus contratos menores." : ""}</p>

</div>

<div class="card viz-root">

## Peso de cada procedimiento

Porcentaje del importe adjudicado (o del número de contratos) que corresponde cada año a cada tipo de procedimiento. Pasa el cursor por una celda para ver el detalle.

```js
const medida = view(Inputs.radio(new Map([["Importe", "importe"], ["Número de contratos", "n"]]), {value: "importe"}));
```

```js
const celdas = d3.rollups(datos, (v) => ({n: d3.sum(v, (d) => d.n), importe: d3.sum(v, (d) => d.importe)}), (d) => d.anio, (d) => d.procedimiento)
  .flatMap(([anio, ps]) => {
    const tot = d3.sum(ps, ([, v]) => v[medida]);
    return ps.map(([procedimiento, v]) => ({anio, procedimiento, ...v, cuota: tot ? v[medida] / tot : 0}));
  });
display(resize((width) => Plot.plot({
  width, height: 40 + PROCS.length * 34, marginLeft: 180,
  x: {label: null, tickFormat: "d", type: "band"},
  y: {label: null, domain: PROCS.filter((p) => celdas.some((c) => c.procedimiento === p))},
  color: {type: "linear", range: ["#e8f1fc", "#1a5fb0"], domain: [0, d3.max(celdas, (d) => d.cuota)], legend: true, label: medida === "n" ? "% de contratos" : "% del importe", tickFormat: (d) => pct.format(d)},
  marks: [
    Plot.cell(celdas, {x: "anio", y: "procedimiento", fill: "cuota", inset: 1, rx: 3}),
    Plot.text(celdas, {x: "anio", y: "procedimiento", text: (d) => d.cuota >= 0.005 ? pct.format(d.cuota) : "", fill: (d) => d.cuota > d3.max(celdas, (c) => c.cuota) * 0.55 ? "white" : "black", fontSize: 11}),
    Plot.tip(celdas, Plot.pointer({x: "anio", y: "procedimiento", title: (d) => `${d.procedimiento} · ${d.anio}\n${nf.format(d.n)} contratos · ${meur(d.importe)}\n${pct.format(d.cuota)} del ${medida === "n" ? "número" : "importe"}`}))
  ]
})));
```

Los contratos **menores** (hasta 15.000 € en servicios y suministros y 40.000 € en obras) y los **negociados sin publicidad** se adjudican sin licitación abierta. Los **derivados de acuerdo marco** se adjudican entre empresas seleccionadas antes en un procedimiento competitivo. «Sin informar»: la fuente no indica el procedimiento.

</div>

<div class="card">

## Principales adjudicatarios

${fuente === "gva" ? htl.html`<a href="#reparto-regcon">Ver el reparto de cada inscripción con varias filas ↓</a>` : ""}

Hasta 300 personas jurídicas por importe adjudicado. ${alcance}. Cuando hay varios adjudicatarios, solo se asignan las cuantías de los lotes si coinciden los NIF y los importes cuadran con el expediente. «Sin importe» cuenta los contratos que se muestran sin atribuirles una cuantía. El importe se divide entre la **línea base** (enero de 2019 – junio de 2023) y el **periodo de estudio** (desde julio de 2023).

```js
const adjFuente = adjudicatarios.filter((d) => d.fuente === fuente && d.anio === ejercicio && d.ambito === ambito);
const busquedaAdj = view(Inputs.search(adjFuente, {format: (n) => `${n.toLocaleString("es-ES")} resultados`, placeholder: "Buscar empresa o NIF…", columns: ["nombre", "nif"]}));
```

```js
const fichaAdj = (nif, nombre) =>
  adjudicatario(nif, nombre, fuente === "gva" ? "REGCON" : "PLACSP", ejercicio, ambito);

display(Inputs.table(busquedaAdj, {
  columns: ["nombre", "importe", "importe_base", "importe_estudio", "contratos", "sin_importe", "organos", "nif"],
  header: {nombre: "Adjudicatario", sin_importe:"Sin importe", nif: "NIF", contratos: "Contratos", organos: "Órganos que contratan", importe: "Importe total", importe_base: "2019 – jun. 2023", importe_estudio: "Desde jul. 2023"},
  format: {nombre:(v,i,rows)=>fichaAdj(rows[i].nif,v), contratos: num, sin_importe:num, organos: num, importe: meur, importe_base: meur, importe_estudio: meur},
  width: {nombre: 225, sin_importe:90, nif: 90, contratos: 75, organos: 90, importe: 95, importe_base: 115, importe_estudio: 115},
  sort: "importe", reverse: true, rows: 15, select: false
}));
```

</div>

<div id="reparto-regcon">

```js
// Mantener la inscripción solicitada mientras se consulta la misma fuente.
// El selector de ejercicio puede emitir más de un evento por cambio.
const registroSolicitado = fuente === "gva" ? param("registro") : null;
```

```js
import {repartosRegcon, ubicarConsulta} from "./components/repartos.js";
const subregistro = await repartosRegcon(fuente, ejercicio, registroSolicitado);
display(subregistro ?? document.createTextNode(""));
ubicarConsulta();
```

</div>

<div class="card">

## Mancomunidades, consorcios y otras entidades locales

Esta comparación utiliza la serie completa de PLACSP para calcular el grupo de referencia de cada entidad. Tiene sus propios filtros.

Entidades locales que no son un ayuntamiento ni una diputación: mancomunidades, consorcios (de residuos, de bomberos,
de aguas…), las entidades metropolitanas de València y las entidades locales menores. Se identifican por el NIF del
[Inventario de Entes del Sector Público Local](https://serviciostelematicosext.hacienda.gob.es/sgcief/InventarioBDGEL)
de Hacienda. Los consorcios aparecen bajo la entidad de la que dependen según el inventario; si dependen de una
diputación, cuentan como diputación. Solo se muestran las entidades con al menos ${MIN_CONTRATOS} contratos (PLACSP, desde 2019).

**Comparación con sus pares.** Cada entidad se compara con las del mismo tipo y el mismo tramo de volumen
(menos de 50 contratos, de 50 a 199, 200 o más), porque la proporción de menores y de alertas depende mucho del
número de contratos. Los tipos con menos de 5 entidades se agrupan. El *percentil* indica qué parte de sus pares tiene
una proporción menor de contratos con alertas (o con una puntuación de riesgo de 1 o más, es decir, con alertas
de más peso; ver [Indicadores de riesgo](./indicadores)): 90 quiere decir que está por encima del 90 % de sus pares. Sin percentil, el grupo tiene menos de 5 entidades. Un percentil alto es un motivo para mirar
sus contratos, no una conclusión sobre su gestión.

```js
const MIN_CONTRATOS = d3.min(otrasEL, (d) => d.contratos);
const TIPO_EL = {mancomunidad: "Mancomunidad", consorcio: "Consorcio", area_metropolitana: "Entidad metropolitana", entidad_local_menor: "Entidad local menor", agrupacion: "Agrupación de municipios", comarca: "Comarca", otra: "Otra"};
const PROV = {"03": "Alicante", "12": "Castellón", "46": "Valencia"};
const tipoEL = view(Inputs.select(new Map([["Todos los tipos", null], ...[...new Set(otrasEL.map((d) => d.tipo))].sort().map((k) => [TIPO_EL[k] ?? k, k])]), {label: "Tipo"}));
```

```js
const otrasF = otrasEL.filter((d) => !tipoEL || d.tipo === tipoEL);
const percentil = (d) => d == null ? "—" : `${Math.round(d * 100)}`;
display(Inputs.table(otrasF, {
  columns: ["nombre", "tipo", "contratos", "importe", "tasa_alertas", "tasa_alertas_pares", "pct_tasa_alertas", "pct_tasa_alta", "cuota_menores", "importe_estudio", "provincia"],
  header: {nombre: "Entidad", tipo: "Tipo", provincia: "Provincia", contratos: "Contratos", importe: "Importe", importe_estudio: "Desde jul. 2023", cuota_menores: "% menores", tasa_alertas: "% con alertas", tasa_alertas_pares: "% con alertas (mediana de sus pares)", pct_tasa_alertas: "Percentil de alertas", pct_tasa_alta: "Percentil de puntuación ≥ 1"},
  format: {tipo: (d) => TIPO_EL[d] ?? d, provincia: (d) => PROV[d] ?? "—", contratos: num, importe: meur, importe_estudio: meur, cuota_menores: (d) => pct.format(d), tasa_alertas: (d) => pct.format(d), tasa_alertas_pares: (d) => pct.format(d), pct_tasa_alertas: percentil, pct_tasa_alta: percentil},
  width: {nombre: 260, tipo: 130, provincia: 80, contratos: 75, importe: 85, importe_estudio: 100, cuota_menores: 80, tasa_alertas: 90, tasa_alertas_pares: 120, pct_tasa_alertas: 90, pct_tasa_alta: 110},
  sort: "importe", reverse: true, rows: 12, select: false
}));
```

</div>

<div class="card">

## Contratos de un millón de euros o más

En servicios financieros, el importe publicado puede ser un límite de la oferta. Por ejemplo, los 100 millones
del expediente 04101/2021/212-SER de València corresponden al [saldo medio exento de comisión que ofrecía
una entidad](https://contrataciondelestado.es/wps/wcm/connect/PLACE_es/Site/area/docAccCmpnt?DocumentIdParam=74bb57b8-b41d-47e0-968e-a6edf8556718&cmpntname=GetDocumentsById&source=library&srv=cmpnt#page=4). Esa cifra no acredita un pago del Ayuntamiento.

```js
const grandesF = grandes.filter((d) => d.fuente === fuente &&
  (!ambito || d.ambito === ambito) &&
  (!ejercicio || d.anio === ejercicio));
display(htl.html`<p class="muted">${alcance}</p>`);
const busquedaG = view(Inputs.search(grandesF, {format: (n) => `${n.toLocaleString("es-ES")} resultados`, placeholder: "Buscar por objeto, órgano o adjudicatario…", columns: ["objeto", "organo", "adjudicatarios"]}));
```

```js
display(Inputs.table(busquedaG, {
  columns: ["fecha", "organo", "objeto", "importe", "adjudicatarios", "procedimiento", "ofertas", "link"],
  header: {fecha: "Fecha", organo: "Órgano", objeto: "Objeto", procedimiento: "Procedimiento", ofertas: "Ofertas", adjudicatarios: "Adjudicatario(s)", importe: "Importe", link: "Ficha"},
  format: {
    fecha, importe: meur, ofertas: (d) => d == null ? "—" : String(d),
    link: (d) => d ? htl.html`<a href=${d} target=_blank rel=noopener>PLACSP ↗</a>` : "—"
  },
  width: {fecha: 85, organo: 190, objeto: 300, procedimiento: 150, ofertas: 60, adjudicatarios: 200, importe: 85, link: 80},
  sort: "importe", reverse: true, rows: 15, select: false
}));
```

${fuente === "gva" ? htl.html`<p class="muted">El Registro de la Generalitat solo enlaza la ficha de PLACSP en una parte de los contratos; el resto se puede localizar por objeto y fecha en <a href="https://dadesobertes.gva.es/es/dataset?q=eco-gvo-contratos" target=_blank rel=noopener>dadesobertes.gva.es</a> (conjuntos <code>eco-gvo-contratos-AAAA</code>).</p>` : ""}

</div>

## Anuncios en el Diario Oficial de la UE (TED)

Los contratos que superan los umbrales europeos (por ejemplo, 5,5 millones en obras) deben publicarse también en TED, la versión
digital del Diario Oficial de la Unión Europea (DOUE). Desde noviembre de 2023 los anuncios usan un formato nuevo (**eForms**)
que informa del número de ofertas recibidas en cada lote.

```js
const tedAnual = d3.rollups(ted.filter((d) => d.tipo === "Licitación" || d.tipo === "Adjudicación"), (v) => d3.sum(v, (d) => d.n), (d) => d.anio, (d) => d.tipo)
  .flatMap(([anio, ts]) => ts.map(([tipo, n]) => ({anio, tipo, n})));
const unica = d3.rollups(ted.filter((d) => d.esquema === "eforms" && d.tipo === "Adjudicación"), (v) => ({con: d3.sum(v, (d) => d.n_con_ofertas), algun: d3.sum(v, (d) => d.n_algun_lote_unico), todos: d3.sum(v, (d) => d.n_oferta_unica)}), (d) => d.anio)
  .map(([anio, v]) => ({anio, ...v, cuota: v.con ? v.algun / v.con : null})).filter((d) => d.con >= 50).sort((a, b) => a.anio - b.anio);
```

<div class="grid grid-cols-2">
<div class="card viz-root">

### Anuncios por año

```js
display(leyenda([["Anuncios de licitación", "var(--series-1)"], ["Anuncios de adjudicación", "var(--series-2)"]]));
display(resize((width) => Plot.plot({
  width, height: 260, marginLeft: 50,
  x: {label: null, tickFormat: "d"},
  y: {label: "Anuncios", grid: true, zero: true, tickFormat: (d) => nf.format(d)},
  color: {domain: ["Licitación", "Adjudicación"], range: ["var(--series-1)", "var(--series-2)"]},
  marks: [
    Plot.ruleY([0]),
    Plot.lineY(tedAnual, {x: "anio", y: "n", stroke: "tipo", strokeWidth: 2}),
    Plot.dot(tedAnual, {x: "anio", y: "n", fill: "tipo", r: 4}),
    Plot.tip(tedAnual, Plot.pointer({x: "anio", y: "n", title: (d) => `${d.anio} · ${d.tipo}\n${nf.format(d.n)} anuncios`}))
  ]
})));
```

Hasta 2023 (formato antiguo) se cuentan todos los anuncios de contratos que se ejecutan en la Comunitat; con el formato eForms, solo los de compradores con sede en la Comunitat.

</div>
<div class="card viz-root">

### Adjudicaciones con una sola oferta en algún lote (formato eForms)

```js
display(resize((width) => Plot.plot({
  width, height: 260, marginLeft: 50,
  x: {label: null, tickFormat: "d", type: "band"},
  y: {label: "% de anuncios de adjudicación", grid: true, domain: [0, 1], tickFormat: (d) => pct.format(d)},
  marks: [
    Plot.barY(unica, {x: "anio", y: "cuota", fill: "var(--series-1)", rx2: 4, insetLeft: 18, insetRight: 18}),
    Plot.text(unica, {x: "anio", y: "cuota", text: (d) => pct.format(d.cuota), dy: -8, fill: "currentColor"}),
    Plot.ruleY([0]),
    Plot.tip(unica, Plot.pointerX({x: "anio", y: "cuota", title: (d) => `${d.anio}\n${nf.format(d.algun)} de ${nf.format(d.con)} adjudicaciones con nº de ofertas tienen algún lote con una sola oferta\n${nf.format(d.todos)} con una sola oferta en todos los lotes`}))
  ]
})));
```

Una sola oferta en un procedimiento abierto es un indicador clásico de baja competencia (Comisión Europea, *Single Market Scoreboard*). No implica irregularidad.

</div>
</div>

```js
const tedImporte = d3.rollups(ted.filter((d) => d.tipo === "Adjudicación"), (v) => ({importe: d3.sum(v, (d) => d.importe ?? 0), descartados: d3.sum(v, (d) => d.n_importe_descartado ?? 0)}), (d) => d.anio)
  .map(([anio, v]) => ({anio, ...v})).sort((a, b) => a.anio - b.anio);
```

<div class="card viz-root">

### Importe adjudicado en anuncios de adjudicación de TED

```js
display(resize((width) => Plot.plot({
  width, height: 240, marginLeft: 60,
  x: {label: null, tickFormat: "d", type: "band"},
  y: {label: "Millones de euros", grid: true, tickFormat: (d) => nf.format(d / 1e6)},
  marks: [
    Plot.barY(tedImporte, {x: "anio", y: "importe", fill: "var(--series-1)", rx2: 4, insetLeft: 18, insetRight: 18}),
    Plot.ruleY([0]),
    Plot.tip(tedImporte, Plot.pointerX({x: "anio", y: "importe", title: (d) => `${d.anio}\n${meur(d.importe)}\n${nf.format(d.descartados)} anuncios con importe descartado`}))
  ]
})));
```

No se suman los **acuerdos marco** (su importe es el techo del acuerdo, no un gasto), las republicaciones de un mismo procedimiento
ni los importes incoherentes con el valor estimado o con la suma de las ofertas ganadoras (errores de unidades en origen). Sin esa limpieza, 2025 sumaría más de 25.000 M€.

</div>

<div id="recursos"></div>

## Recursos de contratación

Elige una resolución para abrir el PDF en la página del fallo. Los filtros de este apartado se aplican al año de la resolución y al acto recurrido, con independencia del año de adjudicación.

```js
import {recursos as recursosTACRC} from "./components/recursos.js";
display(await recursosTACRC());
```

## Cruces entre fuentes

Tres fuentes describen los mismos contratos: comparándolas aparecen contratos que deberían estar publicados en una y no lo están.
Son **listas para comprobar**: un expediente escrito de forma distinta en cada fuente o un anuncio con la región mal declarada producen el mismo resultado que una omisión real.
La [metodología de los cruces](https://github.com/bbotella/observatorio-gasto-valenciano/blob/main/docs/analisis/cruces_contratos.md) explica cómo se han identificado los expedientes y qué casos se excluyen.

```js
const ADMIN = {GVA: "Generalitat y sector público", DIP03: "Diputación de Alicante", DIP12: "Diputación de Castellón", DIP46: "Diputación de Valencia", ayuntamientos: "Ayuntamientos", otros: "Otros"};
// Contratos SARA por administración (resumen) y, de ellos, los que siguen sin anuncio tras
// buscarlos en la API de TED sin filtro territorial (verificación).
const grupoAdmin = (a) => a == null ? "otros" : /^DIP|^GVA$/.test(a) ? a : /^\d{5}$/.test(a) ? "ayuntamientos" : "otros";
const sinVerif = d3.rollup(saraSinTed.filter((d) => (d.verificacion ?? "no_encontrado") === "no_encontrado"), (v) => ({n: v.length, valor: d3.sum(v, (d) => d.valor_estimado ?? 0)}), (d) => grupoAdmin(d.administracion));
const saraTabla = d3.rollups(saraResumen, (v) => d3.sum(v, (d) => d.sara), (d) => d.administracion)
  .map(([a, sara]) => ({administracion: ADMIN[a] ?? a, sara, sin: sinVerif.get(a)?.n ?? 0, valor: sinVerif.get(a)?.valor ?? 0}))
  .map((d) => ({...d, cuota: d.sin / d.sara})).sort((a, b) => b.sara - a.sara);
const sinTrasVerif = d3.rollup(regconSin.filter((d) => !d.en_placsp && d.verificacion !== "encontrado"), (v) => ({n: v.length, importe: d3.sum(v, (d) => d.importe ?? 0)}), (d) => d.anio);
const regconAnual = d3.rollups(regconResumen, (v) => ({n: d3.sum(v, (d) => d.contratos), sin: d3.sum(v, (d) => d.sin_placsp)}), (d) => d.anio)
  .map(([anio, v]) => ({anio, ...v, verif: sinTrasVerif.get(anio)?.n ?? 0, importe: sinTrasVerif.get(anio)?.importe ?? 0}))
  .map((d) => ({...d, cuota: d.verif / d.n})).sort((a, b) => a.anio - b.anio);
```

<div class="card">

### Contratos armonizados sin anuncio en el Diario Oficial de la UE (${periodoAnual(saraResumen)})

Los contratos sujetos a regulación armonizada (SARA), es decir, los que superan los umbrales europeos, deben anunciarse en el
Diario Oficial de la UE (art. 135 LCSP). Se buscan en TED las licitaciones de PLACSP marcadas como SARA. Se excluyen los contratos
basados en acuerdos marco, las prórrogas y los negociados sin publicidad.

```js
display(Inputs.table(saraTabla, {
  columns: ["administracion", "sara", "sin", "cuota", "valor"],
  header: {administracion: "Administración", sara: "Armonizados", sin: "Sin anuncio (verificado)", cuota: "% sin anuncio", valor: "Valor sin anuncio"},
  format: {sara: num, sin: num, cuota: (d) => pct.format(d), valor: meur},
  width: {administracion: 180, sara: 100, sin: 160, cuota: 100, valor: 130},
  select: false, rows: 8
}));
const VERIF = {no_encontrado: "No está en TED", encontrado: "Sí está en TED (con otra región o expediente)"};
const nVerif = d3.rollup(saraSinTed, (v) => v.length, (d) => d.verificacion);
const verifSel = view(Inputs.radio(new Map([["Sin anuncio tras verificar", "no_encontrado"], ["Todos", null]]), {label: "Mostrar", value: "no_encontrado"}));
```

Cada contrato se ha buscado además en todo TED, **sin limitar la búsqueda a la Comunitat** (por expediente y por palabras del objeto):
${num(nVerif.get("encontrado") ?? 0)} sí tenían anuncio (con otra región o expediente) y ${num(nVerif.get("no_encontrado") ?? 0)} siguen sin aparecer.

```js
const busquedaS = view(Inputs.search(saraSinTed.filter((d) => !verifSel || d.verificacion === verifSel), {format: (n) => `${n.toLocaleString("es-ES")} resultados`, placeholder: "Buscar por órgano, objeto o expediente…", columns: ["organo_nombre", "objeto", "expediente"]}));
```

```js
display(Inputs.table(busquedaS, {
  columns: ["fecha_publicacion", "organo_nombre", "objeto", "valor_estimado", "procedimiento", "expediente", "verificacion", "link"],
  header: {fecha_publicacion: "Publicación", organo_nombre: "Órgano", expediente: "Expediente", objeto: "Objeto", procedimiento: "Procedimiento", valor_estimado: "Valor estimado", verificacion: "Verificación", link: "Ficha"},
  format: {fecha_publicacion: fecha, valor_estimado: meur, verificacion: (d) => VERIF[d] ?? "—", link: (d) => d ? htl.html`<a href=${d} target=_blank rel=noopener>PLACSP ↗</a>` : "—"},
  width: {fecha_publicacion: 90, organo_nombre: 220, expediente: 150, objeto: 320, procedimiento: 110, valor_estimado: 90, link: 80},
  sort: "valor_estimado", reverse: true, rows: 12, select: false
}));
```

</div>

<div class="card">

### Contratos del Registro de la Generalitat que no aparecen en PLACSP

Contratos (sin contar los menores) inscritos en el Registro Oficial de Contratos de la Generalitat cuyo expediente no se encuentra en PLACSP, donde la ley obliga a publicarlos en el perfil de contratante (art. 63 LCSP).
También se listan los que sí aparecen pero con un adjudicatario distinto (a menudo UTE o cambios de NIF).

```js
display(Inputs.table(regconAnual, {
  columns: ["anio", "n", "sin", "verif", "cuota", "importe"],
  header: {anio: "Año", n: "Contratos (sin menores)", sin: "Expediente no hallado", verif: "No publicados (verificado)", cuota: "% no publicados", importe: "Importe no publicado"},
  format: {anio: (d) => String(d), n: num, sin: num, verif: num, cuota: (d) => pct1.format(d), importe: meur},
  width: {anio: 50, n: 150, sin: 150, verif: 150, cuota: 110, importe: 140},
  select: false, rows: 10
}));
const soloSin = view(Inputs.toggle({label: "Solo los no publicados en PLACSP", value: true}));
const nVerifR = d3.rollup(regconSin.filter((d) => !d.en_placsp), (v) => v.length, (d) => d.verificacion);
```

```js
const busquedaR = view(Inputs.search(regconSin.filter((d) => !soloSin || (!d.en_placsp && d.verificacion !== "encontrado")), {format: (n) => `${n.toLocaleString("es-ES")} resultados`, placeholder: "Buscar por órgano, objeto o adjudicatario…", columns: ["organo", "unidad", "objeto", "adjudicatario", "expediente"]}));
```

```js
display(Inputs.table(busquedaR, {
  columns: ["anio", "organo", "objeto", "importe", "adjudicatario", "en_placsp", "procedimiento", "expediente"],
  header: {anio: "Año", organo: "Órgano", expediente: "Expediente", objeto: "Objeto", procedimiento: "Procedimiento", adjudicatario: "Adjudicatario", importe: "Importe", en_placsp: "En PLACSP"},
  format: {anio: (d) => String(d), importe: meur, adjudicatario: (d) => d ?? "—", en_placsp: (d) => d ? "Sí (otro adjudicatario)" : "No"},
  width: {anio: 50, organo: 200, expediente: 150, objeto: 300, procedimiento: 120, adjudicatario: 180, importe: 80, en_placsp: 110},
  sort: "importe", reverse: true, rows: 12, select: false
}));
```

<p class="muted">De los contratos sin el mismo expediente en PLACSP, ${num(nVerifR.get("encontrado") ?? 0)} aparecen al buscarlos en todo PLACSP (expediente con sufijos u otro órgano, o mismo objeto, importe y fecha); ${num(nVerifR.get("no_encontrado") ?? 0)} no aparecen. Solo se muestra el nombre del adjudicatario cuando es una persona jurídica.</p>

</div>

<div id="encomiendas"></div>

## Encomiendas de gestión

Consulta las encomiendas que el registro identifica como tales. El archivo histórico de [GVA Oberta](https://gvaoberta.gva.es/es/comandes-de-gestio) contiene también publicaciones por departamento que quedan fuera de esta consulta.

```js
import {encomiendas as registroEncomiendas} from "./components/encomiendas.js";
display(await registroEncomiendas());
```

## Encargos a medios propios

Consulta los encargos publicados en la Plataforma de Contratación del Sector Público y abre las fichas originales en Registros locales y encargos.

```js
display(bloqueEnlaces("ogv", relacionados(["./local?vista=encargos", "Consultar encargos en PLACSP →"])));
```

La siguiente tabla reúne una selección histórica de ${num(encargos.length)} documentos de GVA Oberta. Las series pueden solaparse y se presentan por separado.

```js
display(Inputs.table(encargos, {
  columns: ["anio", "organo_encargante", "medio_propio", "objeto", "importe", "es_emergencia", "tipo", "codigo"],
  header: {anio: "Año", codigo: "Código", organo_encargante: "Órgano que encarga", medio_propio: "Medio propio", objeto: "Objeto", importe: "Importe", es_emergencia: "Emergencia", tipo: "Tipo"},
  format: {anio: String, importe: meur, codigo: (d) => d ?? "—", es_emergencia: (d) => d ? "Sí" : ""},
  width: {anio: 50, codigo: 75, organo_encargante: 200, medio_propio: 140, objeto: 400, importe: 85, es_emergencia: 80, tipo: 90},
  sort: "importe", reverse: true, rows: 12, select: false
}));
```

Ver también: [Indicadores de riesgo](./indicadores) (alertas por contrato y por órgano) · [Antes y después de julio de 2023](./comparacion).
