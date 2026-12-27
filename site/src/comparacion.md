---
title: Antes y después de julio de 2023
toc: false
---

# Antes y después de julio de 2023

<div class="warning" label="Cómo leer esta página">
Se compara la <strong>línea base</strong> (enero de 2019 – junio de 2023) con el <strong>periodo de estudio</strong>
(desde julio de 2023). Un cambio estadísticamente significativo (que difícilmente se debe al azar) indica que algo ha
cambiado en la forma de contratar de un órgano, no que haya una irregularidad. Hay que tener en cuenta que:
<ul>
<li>en mayo de 2023 también cambiaron los gobiernos municipales;</li>
<li>la DANA de octubre de 2024 disparó las contrataciones de emergencia (el Decreto-ley 11/2024 declara de emergencia las actuaciones derivadas de la DANA);</li>
<li>en la Generalitat, la reestructuración de consellerias de 2023 cambió el nombre de muchos órganos, que no se pueden comparar entre periodos;</li>
<li>los contratos basados en acuerdos marco se excluyen de las tasas porque su forma de registro cambia a partir de 2024.</li>
</ul>
</div>

```js
import {leerParquet} from "./components/parquet.js";
import {div as bloqueEnlaces, links as relacionados} from "./components/ui.js";
display(bloqueEnlaces("ogv",relacionados(["./contraste?vista=gobierno", "Comparar los cambios de gobierno en los municipios →"],["./tesoreria", "Tesorería de la Generalitat →"])));
```

<style>
.viz-root { --series-1: #257de0; --series-2: #f47230; --rule: #888888; }
@media (prefers-color-scheme: dark) {
  :root:where(:not([data-theme="light"])) .viz-root { --series-1: #338ced; --series-2: #e76624; --rule: #9c9c9c; }
}
</style>

```js
const FUENTES = {
  placsp: {
    serie: FileAttachment("data/serie_mensual.parquet"),
    cambios: FileAttachment("data/cambios_organos.parquet"),
    emergentes: FileAttachment("data/proveedores_emergentes.parquet")
  },
  gva: {
    serie: FileAttachment("data/serie_mensual_gva.parquet"),
    cambios: FileAttachment("data/cambios_organos_gva.parquet"),
    emergentes: FileAttachment("data/proveedores_emergentes_gva.parquet")
  }
};
const fuente = view(Inputs.radio(new Map([
  ["Registro Oficial de Contratos de la Generalitat", "gva"],
  ["Plataforma de Contratación del Sector Público (todas las administraciones)", "placsp"]
]), {label: "Fuente", value: "gva"}));
```

```js
const serie = await leerParquet(FUENTES[fuente].serie);
const cambios = await leerParquet(FUENTES[fuente].cambios);
const emergentes = await leerParquet(FUENTES[fuente].emergentes);
```

```js
const pct = new Intl.NumberFormat("es-ES", {style: "percent", maximumFractionDigits: 0});
const pp = (d) => `${d > 0 ? "+" : ""}${Math.round(d * 100)} puntos`;
const nf = new Intl.NumberFormat("es-ES", {useGrouping: "always"});
import {meur} from "./components/fmt.js";
const AMBITO = {autonomica: "Generalitat y sector público autonómico", local: "Entidades locales"};
const METRICA = {
  oferta_unica: "Licitaciones con una sola oferta",
  negociado_sin_publicidad: "Contratos por negociado sin publicidad",
  emergencia: "Contratos de emergencia",
  emergencia_sin_dana: "Contratos de emergencia, sin la DANA (solo Generalitat)",
  menores: "Contratos menores (sobre el total)"
};
const SERIE_COL = {oferta_unica: "tasa_oferta_unica", negociado_sin_publicidad: "tasa_nsp", emergencia: "tasa_emergencia", emergencia_sin_dana: "tasa_emergencia_sin_dana", menores: "cuota_menores"};
```

```js
const metrica = view(Inputs.select(new Map(Object.entries(METRICA).map(([k, v]) => [v, k])), {label: "Indicador"}));
```

<div class="card viz-root">

## ${METRICA[metrica]} por mes

```js
const datos = Array.from(serie)
  .filter((d) => d.ambito in AMBITO && d[SERIE_COL[metrica]] != null
    && (metrica === "oferta_unica" ? Number(d.n_competitivos) >= 20 : Number(d.contratos) >= 20))
  .map((d) => ({mes: new Date(d.mes), ambito: AMBITO[d.ambito], valor: d[SERIE_COL[metrica]], contratos: d.contratos}));
const ultimos = d3.rollups(datos, (v) => v.at(-1), (d) => d.ambito).map(([, d]) => d);
display(Plot.plot({
  height: 360, marginRight: 230,
  x: {label: null, type: "time"},
  y: {label: "Porcentaje", tickFormat: (d) => pct.format(d), grid: true, zero: true},
  color: {legend: true, domain: Object.values(AMBITO).filter((a) => datos.some((d) => d.ambito === a)), range: ["var(--series-1)", "var(--series-2)"]},
  marks: [
    Plot.ruleX([new Date("2023-07-01")], {stroke: "var(--rule)", strokeDasharray: "4,3"}),
    Plot.text([new Date("2023-07-01")], {x: (d) => d, frameAnchor: "top", text: () => "Jul. 2023", dx: 4, textAnchor: "start", fill: "currentColor"}),
    Plot.ruleX([new Date("2024-10-29")], {stroke: "var(--rule)", strokeDasharray: "4,3"}),
    Plot.text([new Date("2024-10-29")], {x: (d) => d, frameAnchor: "top", text: () => "DANA", dx: 4, textAnchor: "start", fill: "currentColor"}),
    Plot.lineY(datos, {x: "mes", y: "valor", stroke: "ambito", strokeWidth: 2}),
    Plot.text(ultimos, {x: "mes", y: "valor", text: "ambito", dx: 8, textAnchor: "start", fill: "currentColor"}),
    Plot.ruleY([0]),
    Plot.tip(datos, Plot.pointerX({x: "mes", y: "valor", title: (d) => `${d.ambito}\n${d.mes.toLocaleDateString("es-ES", {month: "long", year: "numeric"})}\n${pct.format(d.valor)} · ${nf.format(Number(d.contratos))} contratos`}))
  ]
}));
```

Solo se muestran los meses con al menos 20 contratos en cada ámbito (para la tasa de oferta única, 20 licitaciones competitivas con número de ofertas conocido). La línea «Jul. 2023» marca el inicio del periodo de estudio y «DANA», el 29 de octubre de 2024.

</div>

<div class="card">

## Órganos con cambios significativos

Órganos con al menos 10 contratos en cada periodo cuyo cambio es estadísticamente significativo: q-valor inferior a 0,05. El
**q-valor** es la probabilidad de que el cambio sea casualidad, corregida porque se comparan muchos órganos a la vez
(método de Benjamini-Hochberg). «Cambio» es la diferencia en puntos porcentuales.

```js
const sig = Array.from(cambios).filter((d) => d.metrica === metrica && d.q_valor < 0.05).sort((a, b) => b.diferencia - a.diferencia);
display(sig.length ? Inputs.table(sig, {
  columns: ["organo_nombre", "provincia", "tasa_base", "tasa_estudio", "diferencia", "n_base", "n_estudio", "q_valor"],
  header: {organo_nombre: "Órgano", provincia: "Provincia", tasa_base: "Línea base", tasa_estudio: "Estudio", diferencia: "Cambio", n_base: "Contratos (base)", n_estudio: "Contratos (estudio)", q_valor: "q-valor"},
  format: {tasa_base: pct.format, tasa_estudio: pct.format, diferencia: pp, n_base: (d) => nf.format(Number(d)), n_estudio: (d) => nf.format(Number(d)), q_valor: (d) => d < 0.001 ? "< 0,001" : d.toFixed(3).replace(".", ",")},
  width: {organo_nombre: 300, provincia: 110, tasa_base: 90, tasa_estudio: 80, diferencia: 100, n_base: 130, n_estudio: 140, q_valor: 80}, rows: 15, select: false
}) : htl.html`<p class="muted">Todavía no hay órganos con datos suficientes en ambos periodos (la descarga del histórico de contratos está en curso).</p>`);
```

</div>

<div class="card">

## Proveedores emergentes

Adjudicatarios que tenían menos del 5 % del importe de un órgano en la línea base (o no aparecían) y tienen al menos el 20 % en el periodo de estudio. Solo órganos con al menos 10 contratos y 100.000 € en cada periodo. Cuando la cuota procede de un único contrato grande suele tratarse de una licitación periódica que ha cambiado de adjudicatario; son más significativos los casos con varios contratos.

```js
display(emergentes.numRows ? Inputs.table(emergentes, {
  columns: ["organo_nombre", "nombre", "cuota_base", "cuota_estudio", "importe_estudio", "contratos_estudio"],
  header: {organo_nombre: "Órgano", nombre: "Adjudicatario", cuota_base: "Cuota en la línea base", cuota_estudio: "Cuota desde jul. 2023", importe_estudio: "Importe desde jul. 2023", contratos_estudio: "Contratos"},
  format: {cuota_base: pct.format, cuota_estudio: pct.format, importe_estudio: meur, contratos_estudio: (d) => nf.format(Number(d))},
  sort: "importe_estudio", reverse: true, width: {organo_nombre: 280, nombre: 240, cuota_base: 150, cuota_estudio: 150, importe_estudio: 160, contratos_estudio: 80}, rows: 15, select: false
}) : htl.html`<p class="muted">Todavía no hay datos suficientes de la línea base.</p>`);
```

</div>
