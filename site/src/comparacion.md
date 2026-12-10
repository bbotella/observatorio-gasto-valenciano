---
title: Antes y después de julio de 2023
toc: false
---

# Antes y después de julio de 2023

<div class="warning" label="Cómo leer esta página">
Se compara la <strong>línea base</strong> (enero de 2019 – junio de 2023) con el <strong>periodo de estudio</strong>
(desde julio de 2023). Un cambio estadísticamente significativo indica que algo ha cambiado en la forma de
contratar de un órgano, no que haya una irregularidad. Hay que tener en cuenta que en mayo de 2023 también
cambiaron los gobiernos municipales, y que la DANA de octubre de 2024 disparó las contrataciones de emergencia
(el Decreto-ley 11/2024 declara de emergencia las actuaciones derivadas de la DANA). En la Generalitat, además, la
reestructuración de consellerias de 2023 cambió el nombre de muchos órganos, que no se pueden comparar entre periodos.
Los contratos basados en acuerdos marco se excluyen de las tasas porque su forma de registro cambia a partir de 2024.
</div>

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
  ["Registro Oficial de Contratos de la Generalitat (2019 – hoy)", "gva"],
  ["Plataforma de Contratación del Sector Público (todas las administraciones; histórico en carga)", "placsp"]
]), {label: "Fuente", value: "gva"}));
```

```js
const serie = await FUENTES[fuente].serie.parquet();
const cambios = await FUENTES[fuente].cambios.parquet();
const emergentes = await FUENTES[fuente].emergentes.parquet();
```

```js
const pct = new Intl.NumberFormat("es-ES", {style: "percent", maximumFractionDigits: 0});
const pp = (d) => `${d > 0 ? "+" : ""}${Math.round(d * 100)} p.p.`;
const meur = (d) => d == null ? "—" : d >= 1e6 ? `${(d / 1e6).toLocaleString("es-ES", {maximumFractionDigits: 1})} M€` : `${Math.round(d / 1e3).toLocaleString("es-ES")} k€`;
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
    Plot.tip(datos, Plot.pointerX({x: "mes", y: "valor", title: (d) => `${d.ambito}\n${d.mes.toLocaleDateString("es-ES", {month: "long", year: "numeric"})}\n${pct.format(d.valor)} · ${d.contratos} contratos`}))
  ]
}));
```

Solo se muestran los meses con al menos 20 contratos en cada ámbito (20 licitaciones competitivas con nº de ofertas conocido, para la tasa de oferta única).

</div>

<div class="card">

## Órganos con cambios significativos

Diferencias con un q-valor (Benjamini-Hochberg) inferior a 0,05, comparando órganos con al menos 10 contratos en cada periodo.

```js
const sig = Array.from(cambios).filter((d) => d.metrica === metrica && d.q_valor < 0.05).sort((a, b) => b.diferencia - a.diferencia);
display(sig.length ? Inputs.table(sig, {
  columns: ["organo_nombre", "provincia", "tasa_base", "tasa_estudio", "diferencia", "n_base", "n_estudio", "q_valor"],
  header: {organo_nombre: "Órgano", provincia: "Provincia", tasa_base: "Línea base", tasa_estudio: "Estudio", diferencia: "Cambio", n_base: "Contratos (base)", n_estudio: "Contratos (estudio)", q_valor: "q-valor"},
  format: {tasa_base: pct.format, tasa_estudio: pct.format, diferencia: pp, q_valor: (d) => d < 0.001 ? "< 0,001" : d.toFixed(3)},
  width: {organo_nombre: 340}, rows: 15
}) : htl.html`<p class="muted">Todavía no hay órganos con datos suficientes en ambos periodos (la descarga del histórico de contratos está en curso).</p>`);
```

</div>

<div class="card">

## Proveedores emergentes

Adjudicatarios que tenían menos del 5 % del importe de un órgano en la línea base (o no aparecían) y tienen al menos el 20 % en el periodo de estudio. Solo órganos con al menos 10 contratos y 100.000 € en cada periodo. Cuando la cuota procede de un único contrato grande suele tratarse de una licitación periódica que ha cambiado de adjudicatario; son más significativos los casos con varios contratos.

```js
display(emergentes.numRows ? Inputs.table(emergentes, {
  columns: ["organo_nombre", "nombre", "cuota_base", "cuota_estudio", "importe_estudio", "contratos_estudio"],
  header: {organo_nombre: "Órgano", nombre: "Adjudicatario", cuota_base: "Cuota base", cuota_estudio: "Cuota estudio", importe_estudio: "Importe (estudio)", contratos_estudio: "Contratos"},
  format: {cuota_base: pct.format, cuota_estudio: pct.format, importe_estudio: meur},
  sort: "importe_estudio", reverse: true, width: {organo_nombre: 300, nombre: 260}, rows: 15
}) : htl.html`<p class="muted">Todavía no hay datos suficientes de la línea base.</p>`);
```

</div>
