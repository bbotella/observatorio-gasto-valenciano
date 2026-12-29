---
title: Subvenciones
toc: true
---

# Subvenciones y ayudas públicas

Ayudas concedidas por la Generalitat, las diputaciones, los ayuntamientos y otros organismos de la Comunitat Valenciana:
cuánto, por qué vía (concurrencia competitiva o concesión directa), quién concede y qué entidades reciben más.

```js
import {leerParquet} from "./components/parquet.js";
import {div as bloqueEnlaces, links as relacionados} from "./components/ui.js";
display(bloqueEnlaces("ogv",relacionados(["#registro","Convenios →"],["#ayudas-convenios","Convenios y pagos →"],["#sanidad","Centros de salud →"],["#primaria","Apuntes de Atención Primaria →"],["#fisabio","Investigación sanitaria →"],["#archivo-convenios","Archivo histórico de convenios →"],["./sociales?vista=ayudas", "Contratos programa y pagos →"],["./inversiones?plan=planifica&vistaPlan=bdns", "Planifica y BDNS →"],["./fondos", "Fondo de Cooperación Municipal →"],["./fondos?vista=planes", "Planes de ayudas →"],["./fondos?vista=regimenes", "Ayudas de Estado y de minimis →"],["./europa", "Fondos europeos →"])));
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
import {leerTextosConvenio} from "./components/convenios.js";
import {meur, nf, pct, pct1, fecha, num, filas, ETIQUETA_IND, aniosDisponibles, periodoAnual} from "./components/fmt.js";
const bdns = filas(await leerParquet(FileAttachment("data/subv_bdns_anual.parquet")));
const gvaAnual = filas(await leerParquet(FileAttachment("data/subv_gva_anual.parquet")));
const concedentes = filas(await leerParquet(FileAttachment("data/subv_concedentes.parquet"))).map((d) => ({...d, directa: d.importe ? (d.importe_directa ?? 0) / d.importe : null}));
const beneficiarios = filas(await leerParquet(FileAttachment("data/subv_beneficiarios.parquet"))).map((d) => ({...d, directa: d.importe ? (d.importe_directa ?? 0) / d.importe : null}));
const programas = filas(await leerParquet(FileAttachment("data/subv_programas.parquet")));
const dana = filas(await leerParquet(FileAttachment("data/subv_dana.parquet")));
const pagoSuperior = filas(await leerParquet(FileAttachment("data/pago_superior.parquet")));
const convAnual = filas(await leerParquet(FileAttachment("data/convenios_anual.parquet")));
const convDetalle = filas(await leerParquet(FileAttachment("data/convenios.parquet"))).map(leerTextosConvenio);
const convenios = filas(await leerParquet(FileAttachment("data/convenios_registro.parquet"))).map(leerTextosConvenio);
const convAyudas = filas(await leerParquet(FileAttachment("data/convenios_ayudas.parquet")));
const convSanidad = filas(await leerParquet(FileAttachment("data/sanidad_convenios.parquet")));
const convArchivo = filas(await leerParquet(FileAttachment("data/convenios_abiertos.parquet")));
const danaBenef = filas(await leerParquet(FileAttachment("data/dana_beneficiarios.parquet")));
const danaContratistas = filas(await leerParquet(FileAttachment("data/dana_contratistas.parquet")));
const danaContratos = filas(await leerParquet(FileAttachment("data/dana_contratos_resumen.parquet")))[0];
const gvaConc = filas(await leerParquet(FileAttachment("data/subv_gva_concedentes.parquet")));
const omision = filas(await leerParquet(FileAttachment("data/omision_bdns.parquet")));
const subvAlertas = filas(await leerParquet(FileAttachment("data/subvenciones_alertas.parquet")));
const defs = new Map(filas(await leerParquet(FileAttachment("data/indicadores.parquet"))).map((d) => [d.indicador, d]));
const resumen = await FileAttachment("data/resumen.json").json();
const leyenda = (items) => htl.html`<div class="leyenda">${items.map(([t, c]) => htl.html`<span style="--c:${c}">${t}</span>`)}</div>`;
const AMBITO = {autonomica: "Generalitat y sector autonómico", local: "Entidades locales", otros: "Otros (universidades, cámaras…)"};
const bdnsConv = (n) => `https://www.infosubvenciones.es/bdnstrans/GE/es/convocatorias/${n}`;
```

<div class="note" label="Fuentes y cobertura">
<strong>Base de Datos Nacional de Subvenciones (BDNS)</strong>. Se han recogido ${num(resumen.bdns?.n)} concesiones de órganos de la Comunitat
del ${fecha(resumen.bdns?.desde)} al ${fecha(resumen.bdns?.hasta)}. La carga inicial consulta los <strong>últimos cuatro años</strong>. Puede haber diferencias entre la fecha de concesión y la de publicación.
Una modificación puede agrupar varias obras sin que desaparezcan todas las concesiones anteriores.
En «Planifica y BDNS» puedes comprobarlo por entidad y consultar las resoluciones.
<strong>GVA Oberta</strong> (dadesobertes.gva.es): concesiones de la Generalitat del ${fecha(resumen.gva_oberta?.desde)} al ${fecha(resumen.gva_oberta?.hasta)},
con lo <strong>pagado</strong> y los <strong>reintegros</strong> de cada una. Los nombres de personas físicas no se muestran nunca: solo se listan
personas jurídicas (empresas, asociaciones, fundaciones, administraciones).
<strong>Concurrencia competitiva</strong>: la ayuda se convoca públicamente y las solicitudes compiten según criterios fijados de antemano.
<strong>Concesión directa</strong>: se da sin convocatoria competitiva, porque lo prevé el presupuesto (nominativas), una ley o razones excepcionales.
</div>

```js
const danaGva = gvaAnual.filter((d) => d.dana && d.anio >= 2024);
```

<div class="grid grid-cols-4">
  <div class="card"><h2>Concedido (BDNS)</h2><span class="big">${meur(resumen.bdns?.importe)}</span><p class="muted">${num(resumen.bdns?.n)} concesiones, desde ${fecha(resumen.bdns?.desde)}</p></div>
  <div class="card"><h2>Concesión directa</h2><span class="big">${pct.format(d3.sum(bdns.filter((d) => d.concesion_directa), (d) => d.importe) / d3.sum(bdns, (d) => d.importe))}</span><p class="muted">del importe, sin concurrencia competitiva</p></div>
  <div class="card"><h2>Pagado sobre lo concedido (Generalitat)</h2><span class="big">${pct.format(resumen.gva_oberta?.pagado / resumen.gva_oberta?.importe)}</span><p class="muted">${meur(resumen.gva_oberta?.pagado)} de ${meur(resumen.gva_oberta?.importe)}</p></div>
  <div class="card"><h2>Ayudas DANA de la Generalitat</h2><span class="big">${meur(d3.sum(danaGva, (d) => d.importe))}</span><p class="muted">${num(d3.sum(danaGva, (d) => d.n))} concesiones desde nov. 2024</p></div>
</div>

<div class="card viz-root">

## Importe concedido por año y vía de concesión (BDNS)

```js
const ambito = view(Inputs.select(new Map([["Todas las administraciones", null], ...Object.entries(AMBITO).map(([k, v]) => [v, k])]), {label: "Administración"}));
const sinMasivos = view(Inputs.toggle({label: "Excluir programas masivos", value: false}));
```

```js
const base = bdns.filter((d) => (!ambito || d.ambito === ambito) && (!sinMasivos || !d.programa_masivo));
const porVia = d3.rollups(base, (v) => ({importe: d3.sum(v, (d) => d.importe), n: d3.sum(v, (d) => d.n)}), (d) => d.anio, (d) => d.concesion_directa)
  .flatMap(([anio, vs]) => vs.map(([directa, v]) => ({anio, via: directa ? "Concesión directa" : "Concurrencia competitiva", ...v})));
display(leyenda([["Concurrencia competitiva", "var(--series-1)"], ["Concesión directa", "var(--series-2)"]]));
display(resize((width) => Plot.plot({
  width, height: 300, marginLeft: 60,
  x: {label: null, tickFormat: "d", type: "band"},
  y: {label: "Millones de €", grid: true, tickFormat: (d) => nf.format(d / 1e6)},
  color: {domain: ["Concurrencia competitiva", "Concesión directa"], range: ["var(--series-1)", "var(--series-2)"]},
  marks: [
    Plot.barY(porVia, Plot.stackY({x: "anio", y: "importe", fill: "via", insetLeft: 14, insetRight: 14, title: (d) => `${d.anio} · ${d.via}\n${meur(d.importe)} · ${nf.format(d.n)} concesiones`, tip: true})),
    Plot.ruleY([0])
  ]
})));
```

La serie empieza el ${fecha(resumen.bdns?.desde)} y termina el ${fecha(resumen.bdns?.hasta)}. El primer y el último ejercicio pueden ser parciales. **Programas masivos**: convocatorias con 1.000 concesiones o más (ayudas de la PAC, bonos, ayudas DANA a particulares…), regladas y con muchos beneficiarios; conviene separarlas para ver el resto. La concesión directa (art. 22.2 de la Ley 38/2003) es legal, pero es la excepción a la concurrencia.

</div>

<div class="card">

## Quién concede

Los 300 órganos concedentes con más importe en la BDNS (${periodoAnual(bdns)}).

```js
const busquedaConc = view(Inputs.search(concedentes, {format: (n) => `${n.toLocaleString("es-ES")} resultados`, placeholder: "Buscar órgano…", columns: ["nivel2", "nivel3"]}));
```

```js
display(Inputs.table(busquedaConc, {
  columns: ["nivel3", "nivel2", "convocatorias", "n", "importe", "directa"],
  header: {nivel3: "Órgano concedente", nivel2: "Administración", convocatorias: "Convocatorias", n: "Concesiones", importe: "Importe", directa: "% por concesión directa"},
  format: {convocatorias: num, n: num, importe: meur, directa: (d) => d == null ? "—" : pct.format(d)},
  width: {nivel3: 300, nivel2: 200, convocatorias: 100, n: 100, importe: 90, directa: 100},
  sort: "importe", reverse: true, rows: 12, select: false
}));
```

</div>

<div class="card">

## Ayuntamientos sin concesiones en la BDNS

Ayuntamientos que adjudican contratos en la Plataforma de Contratación (PLACSP) pero no tienen **ninguna concesión** registrada en la BDNS
en uno o más años completos (los años de la serie de la BDNS con datos de enero a diciembre).

La Ley General de Subvenciones (art. 20) obliga a comunicar a la BDNS todas las convocatorias y concesiones, también las nominativas.
La Sindicatura de Comptes confirmó en su informe de fiscalización que Xirivella no comunicó las de 2022.

**No es una prueba de omisión**: un ayuntamiento puede no conceder subvenciones, o figurar en la BDNS con otro nombre. Las
transferencias (capítulos 4 y 7 del presupuesto liquidado) incluyen las que se hacen a otras administraciones, que no se registran
como concesiones.

Solo se listan ayuntamientos que **usan la BDNS**: tienen concesiones otros años o registran **convocatorias** en ella. Así, la
ausencia de concesiones no es un hueco de nuestra descarga. Varios ayuntamientos grandes (Santa Pola, Petrer, Alboraia, Requena,
La Nucia…) registran convocatorias pero **ninguna concesión** en todo el periodo (comprobado directamente en la BDNS el 11‑12‑2026).

```js
const busquedaOm = view(Inputs.search(omision.filter((d) => d.poblacion >= 5000), {format: (n) => `${n.toLocaleString("es-ES")} ayuntamientos de 5.000 habitantes o más`, placeholder: "Buscar municipio…", columns: ["municipio"]}));
```

```js
display(Inputs.table(busquedaOm, {
  columns: ["municipio", "poblacion", "anios", "convocatorias_anios_sin_concesiones", "concesiones_otros_anios", "contratos", "transferencias_cap4_7"],
  header: {municipio: "Ayuntamiento", poblacion: "Habitantes", anios: "Años sin concesiones", convocatorias_anios_sin_concesiones: "Convocatorias esos años", concesiones_otros_anios: "Concesiones otros años", contratos: "Contratos esos años", transferencias_cap4_7: "Transferencias (cap. 4 y 7)"},
  format: {poblacion: num, convocatorias_anios_sin_concesiones: num, concesiones_otros_anios: num, contratos: num, transferencias_cap4_7: meur},
  width: {municipio: 180, poblacion: 90, anios: 150, convocatorias_anios_sin_concesiones: 120, concesiones_otros_anios: 120, contratos: 110, transferencias_cap4_7: 150},
  sort: "poblacion", reverse: true, rows: 12, select: false
}));
```

</div>

<div class="card">

## Qué entidades reciben más

Las 500 personas jurídicas con más importe recibido en la BDNS. Muchas son administraciones (ayuntamientos, universidades) que reciben transferencias regladas.

```js
const busquedaBen = view(Inputs.search(beneficiarios, {format: (n) => `${n.toLocaleString("es-ES")} resultados`, placeholder: "Buscar entidad o NIF…", columns: ["nombre", "nif", "concedente_principal"]}));
```

```js
display(Inputs.table(busquedaBen, {
  columns: ["nombre", "nif", "n", "importe", "directa", "concedentes", "concedente_principal"],
  header: {nombre: "Beneficiario", nif: "NIF", n: "Concesiones", importe: "Importe", directa: "% por concesión directa", concedentes: "Órganos que le conceden", concedente_principal: "Concedente principal"},
  format: {n: num, importe: meur, directa: (d) => d == null ? "—" : pct.format(d), concedentes: num},
  width: {nombre: 260, nif: 90, n: 90, importe: 90, directa: 100, concedentes: 110, concedente_principal: 260},
  sort: "importe", reverse: true, rows: 12, select: false
}));
```

</div>

<div class="card">

## Concesiones con alertas

Concesiones a personas jurídicas con alguna alerta de riesgo, ordenadas por puntuación e importe. La **puntuación** suma el peso
de cada indicador que salta: cuanto más alta, más señales y más fiables. Las concesiones a personas físicas no se muestran. La columna **A tener en cuenta** recoge circunstancias que, según
las revisiones manuales, suelen explicar la alerta sin que sea un error: convocatorias con bastantes beneficiarios, pagos
parciales de un mismo convenio, importes pequeños o concesiones en concurrencia competitiva
([metodología](./metodologia#pesos-de-los-indicadores)). Una alerta es un indicio para revisar, no una irregularidad.

```js
const indSubv = [...new Set(subvAlertas.flatMap((d) => d.indicadores.split(", ")))].sort();
const indSel = view(Inputs.select(new Map([["Todos los indicadores", null], ...indSubv.map((k) => [ETIQUETA_IND[k] ?? defs.get(k)?.descripcion?.split(" (")[0] ?? k, k])]), {label: "Indicador"}));
const periodoSel = view(Inputs.select(new Map([["Desde julio de 2023", "estudio"], ["Línea base (2019 a junio de 2023)", "linea_base"], ["Todo el periodo", null]]), {label: "Periodo"}));
```

```js
const subvF = subvAlertas.filter((d) => (!indSel || d.indicadores.split(", ").includes(indSel)) && (!periodoSel || d.periodo === periodoSel));
const busquedaSA = view(Inputs.search(subvF, {format: (n) => `${n.toLocaleString("es-ES")} concesiones`, placeholder: "Buscar entidad, NIF, concedente o convocatoria…", columns: ["beneficiario", "nif", "concedente", "convocatoria"]}));
```

```js
display(Inputs.table(busquedaSA, {
  columns: ["fecha", "beneficiario", "importe", "indicadores", "matiz", "concedente", "convocatoria", "num_convocatoria"],
  header: {fecha: "Fecha", concedente: "Concedente", beneficiario: "Beneficiario", convocatoria: "Convocatoria", importe: "Importe", indicadores: "Indicadores", matiz: "A tener en cuenta", num_convocatoria: "BDNS"},
  format: {
    importe: meur,
    fecha: (d) => d == null ? "—" : new Date(d).toLocaleDateString("es-ES"),
    indicadores: (d) => d?.split(", ").map((k) => ETIQUETA_IND[k] ?? defs.get(k)?.descripcion?.split(" (")[0] ?? k).join(" · "),
    matiz: (d) => (d ?? "").replace(/\b[a-z]+(?:_[a-z0-9]+)+\b/g, (c) => ETIQUETA_IND[c] ?? c),
    num_convocatoria: (d) => d ? htl.html`<a href=${bdnsConv(d)} target=_blank rel=noopener>${d} ↗</a>` : "—"
  },
  rows: 15, select: false,
  width: {fecha: 85, concedente: 200, beneficiario: 220, convocatoria: 280, importe: 85, indicadores: 230, matiz: 240, num_convocatoria: 80}
}));
```

</div>

<div class="card">

## Programas masivos

Convocatorias con 1.000 concesiones o más. La columna «A personas físicas» indica qué parte de las concesiones va a particulares.

```js
const busquedaProg = view(Inputs.search(programas, {format: (n) => `${n.toLocaleString("es-ES")} resultados`, placeholder: "Buscar convocatoria…", columns: ["convocatoria", "concedente"]}));
```

```js
display(Inputs.table(busquedaProg, {
  columns: ["anio", "convocatoria", "n", "importe", "cuota_personas_fisicas", "dana", "concedente", "num_convocatoria"],
  header: {anio: "Año", convocatoria: "Convocatoria", concedente: "Concedente", n: "Concesiones", importe: "Importe", cuota_personas_fisicas: "A personas físicas", dana: "DANA", num_convocatoria: "BDNS"},
  format: {anio: String, n: num, importe: meur, cuota_personas_fisicas: (d) => pct.format(d), dana: (d) => d ? "Sí" : "", num_convocatoria: (d) => htl.html`<a href=${bdnsConv(d)} target=_blank rel=noopener>${d} ↗</a>`},
  width: {anio: 50, convocatoria: 320, concedente: 230, n: 90, importe: 85, cuota_personas_fisicas: 120, dana: 50, num_convocatoria: 90},
  sort: "importe", reverse: true, rows: 10, select: false
}));
```

</div>

## Generalitat: concedido frente a pagado (GVA Oberta)

```js
const gvaPorAnio = d3.rollups(gvaAnual, (v) => ({importe: d3.sum(v, (d) => d.importe), pagado: d3.sum(v, (d) => d.pagado), reintegros: d3.sum(v, (d) => d.reintegros), n: d3.sum(v, (d) => d.n)}), (d) => d.anio)
  .map(([anio, v]) => ({anio, ...v})).sort((a, b) => a.anio - b.anio);
const gvaLargo = gvaPorAnio.flatMap((d) => [{anio: d.anio, serie: "Concedido", valor: d.importe, d}, {anio: d.anio, serie: "Pagado", valor: d.pagado, d}]);
const ultimoGva = d3.max(gvaPorAnio, (d) => d.anio);
```

<div class="card viz-root">

### Por año de concesión

```js
display(leyenda([["Concedido", "var(--series-1)"], ["Pagado", "var(--series-2)"]]));
display(resize((width) => Plot.plot({
  width, height: 280, marginLeft: 55,
  x: {label: null, axis: null},
  fx: {label: null, tickFormat: "d"},
  y: {label: "Millones de €", grid: true, tickFormat: (d) => nf.format(d / 1e6)},
  color: {domain: ["Concedido", "Pagado"], range: ["var(--series-1)", "var(--series-2)"]},
  marks: [
    Plot.barY(gvaLargo, {fx: "anio", x: "serie", y: "valor", fill: "serie", rx2: 3, insetLeft: 1, insetRight: 1}),
    Plot.ruleY([0]),
    Plot.tip(gvaLargo, Plot.pointer({fx: "anio", x: "serie", y: "valor", title: (b) => `${b.anio}\nConcedido: ${meur(b.d.importe)}\nPagado: ${meur(b.d.pagado)} (${pct.format(b.d.pagado / b.d.importe)})\nReintegros: ${meur(b.d.reintegros)}`}))
  ]
})));
```

Lo pagado se asigna al año en que se concedió la ayuda. Las ayudas plurianuales y las de ${ultimoGva} aún se están pagando, así que es normal que su porcentaje pagado sea bajo.

</div>

<div class="card">

### Por órgano concedente

```js
const ejerciciosConc = aniosDisponibles(gvaConc);
const ejercicioCerrado = ejerciciosConc.find((a) => a < Number(resumen.actualizado?.slice(0, 4)));
const anioConc = view(Inputs.select(ejerciciosConc, {label: "Año", value: ejercicioCerrado ?? ejerciciosConc[0], format: String}));
```

```js
const concAnio = gvaConc.filter((d) => d.anio === anioConc).map((d) => ({...d, cuota: d.importe ? d.pagado / d.importe : null}));
display(Inputs.table(concAnio, {
  columns: ["concedente", "n", "importe", "pagado", "cuota", "reintegros"],
  header: {concedente: "Concedente", n: "Concesiones", importe: "Concedido", pagado: "Pagado", cuota: "% pagado", reintegros: "Reintegros"},
  format: {n: num, importe: meur, pagado: meur, cuota: (d) => d == null ? "—" : pct.format(d), reintegros: meur},
  width: {concedente: 340, n: 100, importe: 100, pagado: 100, cuota: 90, reintegros: 100},
  sort: "importe", reverse: true, rows: 10, select: false
}));
```

<p class="muted">Reintegros: dinero que el beneficiario ha tenido que devolver.</p>

</div>

<div class="card">

## Ayudas por la DANA de octubre de 2024

Convocatorias de la Generalitat cuyo título cita la DANA o las inundaciones (GVA Oberta, desde noviembre de 2024).
La mayoría son ayudas directas a particulares y empresas afectadas, reguladas por decreto (Decreto-ley 11/2024 y siguientes).
El listado oficial de municipios afectados (Decreto 164/2024 y ampliaciones) incluye ${num(resumen.municipios_dana)}, todos de la provincia de Valencia.

```js
display(Inputs.table(dana.filter((d) => d.anio >= 2024), {
  columns: ["anio", "convocatoria", "n", "importe", "pagado", "cuota_personas_fisicas", "concedente"],
  header: {anio: "Año", convocatoria: "Convocatoria", concedente: "Concedente", n: "Concesiones", importe: "Concedido", pagado: "Pagado", cuota_personas_fisicas: "A personas físicas"},
  format: {anio: String, n: num, importe: meur, pagado: meur, cuota_personas_fisicas: (d) => pct.format(d)},
  width: {anio: 50, convocatoria: 320, concedente: 220, n: 90, importe: 85, pagado: 85, cuota_personas_fisicas: 120},
  sort: "importe", reverse: true, rows: 10, select: false
}));
```

### Convocatorias con más pagado que concedido

En GVA Oberta, algunas convocatorias registran pagos muy superiores a lo concedido. Se comprueba automáticamente si el exceso
es un múltiplo exacto (el doble, el triple…) y si lo pagado supera la **dotación total** que fija el decreto en el DOGV. Cuando
ocurre, lo más probable es un error en los datos publicados, no un pago real.

Ejemplo: Decreto 130/2025, Plan Endavant. La ayuda es de 3.000 € y la dotación, de 55,2 M€, pero constan 91,2 M€ pagados a razón
de 6.000 € por beneficiario. Según la ejecución presupuestaria, LABORA pagó en todo 2025 69,7 M€ por todas sus ayudas DANA a
empresas y autónomos.

```js
const DIAG = {error_probable_datos: "Error probable en los datos", revisar: "A revisar"};
display(Inputs.table(pagoSuperior, {
  columns: ["convocatoria", "concesiones", "con_exceso", "importe", "pagado", "patron", "dotacion_decreto", "diagnostico"],
  header: {convocatoria: "Convocatoria", concesiones: "Concesiones", con_exceso: "Pagadas de más", importe: "Concedido", pagado: "Pagado", patron: "Exceso", dotacion_decreto: "Dotación del decreto", diagnostico: "Diagnóstico"},
  format: {concesiones: num, con_exceso: num, importe: meur, pagado: meur, dotacion_decreto: meur, patron: (d) => d === "multiplo_exacto" ? "Múltiplo exacto" : d == null ? "—" : "Variable", diagnostico: (d) => DIAG[d] ?? d},
  width: {convocatoria: 300, concesiones: 90, con_exceso: 90, importe: 85, pagado: 85, patron: 110, dotacion_decreto: 130, diagnostico: 170},
  rows: 8, select: false
}));
```

### Empresas y entidades beneficiarias que conviene revisar

Los decretos de ayudas DANA eximen de estar al corriente con Hacienda y la Seguridad Social (Decreto-ley 11/2024, art. 7) y sustituyen
la justificación por la acreditación del daño, con controles sobre una muestra del 5 %. Estas marcas sirven para orientar esos controles; **no implican fraude**.
Solo personas jurídicas.

```js
const MARCAS = {constituida_tras_dana: "Constituida después de la DANA", fuera_zona: "Fuera de las comarcas afectadas", importe_atipico: "Importe > 5 veces la mediana del programa", multiprograma: "En 4 o más programas", contratista_dana: "También contratista DANA"};
const marcaSel = view(Inputs.select(new Map([["Cualquier marca", null], ...Object.entries(MARCAS).map(([k, v]) => [v, k])]), {label: "Marca"}));
```

```js
const benefF = danaBenef.filter((d) => !marcaSel || d[marcaSel])
  .map((d) => ({...d, marcas: Object.entries(MARCAS).filter(([k]) => d[k]).map(([, v]) => v).join(" · ")}));
display(Inputs.table(benefF, {
  columns: ["nombre", "nif", "programas", "concesiones", "importe", "pagado", "comarcas", "fecha_constitucion", "marcas"],
  columns: ["nombre", "nif", "importe", "pagado", "marcas", "programas", "concesiones", "comarcas", "fecha_constitucion"],
  header: {nombre: "Beneficiario", nif: "NIF", programas: "Programas", concesiones: "Concesiones", importe: "Concedido", pagado: "Pagado", comarcas: "Comarca(s)", fecha_constitucion: "Fecha de constitución", marcas: "Marcas"},
  format: {programas: num, concesiones: num, importe: meur, pagado: meur, fecha_constitucion: fecha},
  width: {nombre: 240, nif: 90, programas: 80, concesiones: 90, importe: 85, pagado: 85, comarcas: 150, fecha_constitucion: 100, marcas: 280},
  sort: "importe", reverse: true, rows: 12, select: false
}));
```

### Contratos de la Generalitat por la DANA

${num(danaContratos.contratos)} contratos (${meur(danaContratos.importe)}), ${num(danaContratos.emergencias)} de ellos por **tramitación de emergencia**
(${meur(danaContratos.importe_emergencia)}): sin licitación ni publicidad previa, algo que la ley permite ante una catástrofe (LCSP, art. 120).
Se marcan los adjudicatarios que no habían contratado antes con la Generalitat (desde 2019), las sociedades constituidas menos de un año antes
y los inscritos en el registro de grupos de interés que se reunieron con altos cargos en el año anterior. Las UTE (uniones temporales
de empresas) se crean para cada obra y siempre son «nuevas».

```js
const contratistasT = danaContratistas.map((d) => ({...d, marcas: [
  d.ute ? "UTE" : null,
  d.sin_relacion_previa && !d.ute ? "Sin contratos previos con la GVA" : null,
  d.empresa_reciente ? `Constituida el ${fecha(d.fecha_constitucion)}` : null,
  d.reunion_previa ? "Reunión previa (REGIA)" : null
].filter(Boolean).join(" · ")}));
display(Inputs.table(contratistasT, {
  columns: ["nombre", "contratos", "emergencias", "importe", "cuota", "organos", "marcas"],
  header: {nombre: "Adjudicatario", contratos: "Contratos", emergencias: "De emergencia", importe: "Importe", cuota: "% del total DANA", organos: "Órganos que contratan", marcas: "Marcas"},
  format: {importe: meur, cuota: (d) => pct1.format(d), contratos: num, emergencias: num, organos: num},
  width: {nombre: 260, contratos: 80, emergencias: 100, importe: 85, cuota: 110, organos: 110, marcas: 300},
  sort: "importe", reverse: true, rows: 12, select: false
}));
```

</div>

## Convenios de la Generalitat

Los convenios pueden incluir financiación de distintas entidades y abarcar varios ejercicios. Se muestran los acuerdos que devuelve el [Registro de Convenios de GVA Oberta](https://gvaoberta.gva.es/es/convenios) con el filtro de importe desde 1 € (${periodoAnual(convenios)}). La firma no acredita el pago. Los acuerdos que también figuran en [Encomiendas de gestión](./contratos#encomiendas) se cuentan una sola vez aquí.

```js
const convPorAnio = d3.rollups(convenios, (v) => ({n: v.length, importe: d3.sum(v, (d) => d.importe)}), (d) => d.anio)
  .map(([anio, v]) => ({anio, ...v})).sort((a, b) => a.anio - b.anio);
```

<div class="card viz-root">

### Convenios firmados por año

```js
display(resize((width) => Plot.plot({
  width, height: 240, marginLeft: 55,
  x: {label: null, tickFormat: "d", type: "band"},
  y: {label: "Millones de €", grid: true, tickFormat: (d) => nf.format(d / 1e6)},
  marks: [
    Plot.barY(convPorAnio, {x: "anio", y: "importe", fill: "var(--series-1)", rx2: 4, insetLeft: 12, insetRight: 12}),
    Plot.ruleY([0]),
    Plot.tip(convPorAnio, Plot.pointerX({x: "anio", y: "importe", title: (d) => `${d.anio}\n${num(d.n)} convenios · ${meur(d.importe)}`}))
  ]
})));
```

</div>
<div class="card">

### Consellerias con más importe en convenios (${periodoAnual(convPorAnio)})

```js
display(Inputs.table(d3.rollups(convenios, (v) => ({n: v.length, importe: d3.sum(v, (d) => d.importe)}), (d) => d.organo ?? "Sin indicar")
  .map(([conselleria, v]) => ({conselleria, ...v})), {
  columns: ["conselleria", "n", "importe"], header: {conselleria: "Conselleria u organismo", n: "Convenios", importe: "Importe"},
  format: {n: num, importe: meur}, sort: "importe", reverse: true, rows: 8, select: false, width: {n: 100, importe: 110}
}));
```

</div>

<div id="registro"></div>

### Buscar un convenio

```js
import {registroConvenios, archivoConvenios, conveniosAyudas, asistenciaAmbulatoria} from "./components/convenios.js";
display(registroConvenios(convenios, convDetalle, convAyudas));
```

El filtro de encomiendas distingue los acuerdos identificados por el buscador oficial de los que solo las mencionan en el título. Una mención puede corresponder a una prórroga o modificación.

<div id="ayudas-convenios"></div>

### Convenios, concesiones y pagos

Algunos convenios instrumentan subvenciones. Para esta selección se revisaron las partes, el objeto y el importe de cada acuerdo. Cuando la firma y la concesión tienen distintas fechas, se verificó también la línea de financiación en el texto del convenio. Para mostrar un pago se exige una única ayuda de GVA con el mismo NIF, convocatoria, código de ayuda, fecha de concesión e importe. **El convenio y la ayuda corresponden a la misma financiación.**

```js
display(conveniosAyudas(convAyudas));
```

<div id="sanidad"></div>

### Consultorios y centros de salud

El [modelo de convenio de Sanidad](https://gvaoberta.gva.es/auto/WSRCNV/regconvenios/regc_doc_246443.pdf#page=3) prevé una aportación para que las entidades locales mantengan los centros. La relación de las páginas 7 a 18 cubre 2025–2028. El último trimestre se imputa a 2029. Es una previsión plurianual y la firma de un convenio individual puede cambiarla.

```js
display(asistenciaAmbulatoria(convSanidad));
```

**Dos pueblos con nombres parecidos.** En el [anexo, filas 304 y 305](https://gvaoberta.gva.es/auto/WSRCNV/regconvenios/regc_doc_246443.pdf#page=15), Quatretonda figura con 52.680 € y Quatretondeta con 8.800 €. En el registro, [Quatretonda](https://gvaoberta.gva.es/es/convenios?verDetalle=59838) y [Quatretondeta](https://gvaoberta.gva.es/es/convenios?verDetalle=59840) figuran con 52.680 € cada una. Las anualidades del [convenio que publica Quatretondeta](https://transparencia.quatretondeta.es/wp-content/uploads/2025/09/Convenio-colaboracion-entre-la-Generalitat-Valencia-y-el-Ayuntamiento-para-la-prestacion-de-asistencia-sanitaria-ambulatoria-2025-2029-1.pdf#page=3) suman 8.800 €. Se mantienen las cifras de cada fuente.

<div id="primaria"></div>

### Apuntes de Atención Primaria a entidades locales

La [cláusula tercera del modelo](https://gvaoberta.gva.es/auto/WSRCNV/regconvenios/regc_doc_246443.pdf#page=4) prevé pagos trimestrales, con justificación del gasto y posibilidad de acumular cantidades dentro de la anualidad. La referencia de la tabla divide la previsión de cada línea entre los trimestres del periodo. El último trimestre puede imputarse al ejercicio siguiente.

Se muestran apuntes positivos sin endoso del concepto 22699, «Otros gastos diversos», de la Dirección General de Atención Primaria. Solo se comparan importes si hay una única línea para la entidad, con ficha, NIF y fin de vigencia coincidentes. La tabla agrupa los apuntes de igual importe, entidad y día. **El fichero carece de número de convenio.** No se puede deducir de la tabla cuánto se ha pagado por un convenio ni si un apunte está duplicado.

```js
import {apuntesPrimaria} from "./components/primaria.js";
const pagosPrimaria = filas(await leerParquet(FileAttachment("data/apuntes_primaria.parquet")));
display(apuntesPrimaria(convSanidad, pagosPrimaria));
```

<div id="fisabio"></div>

### Convenios de investigación sanitaria

[Los libros de Fisabio](https://fisabio.san.gva.es/es/fisabio/fisabio-abierta-portal-de-transparencia/cifras/convenios/) permiten comparar las obligaciones económicas de la fundación con las cifras del Registro de Convenios y de los CSV históricos. Para enlazar una fila se exige una inscripción única en cada fuente, una mención a Fisabio y la misma fecha de firma. La falta de enlace puede deberse al umbral de 1 €, a una fecha incompleta o a diferencias de cobertura.

```js
import {conveniosFisabio} from "./components/fisabio.js";
const librosFisabio = filas(await leerParquet(FileAttachment("data/fisabio.parquet")));
const cruceFisabio = filas(await leerParquet(FileAttachment("data/fisabio_cruce.parquet")));
display(conveniosFisabio(librosFisabio, cruceFisabio, convenios, convArchivo));
```

<div id="archivo-convenios"></div>

### Archivo de convenios y firmantes

Los CSV de Dades Obertes cubren ${periodoAnual(convArchivo)}. En 2021 llegan hasta el 22 de noviembre. En algunos casos los importes son compatibles con un redondeo a cinco cifras significativas. Se muestran los dos valores.

**Un ejemplo para comprobar las cifras.** El CSV de 2021 indica 0 € en el código 7224. La [ficha 7224D](https://gvaoberta.gva.es/es/convenios?verDetalle=7224D) y la cláusula quinta del [convenio con la Universidad de Alicante (ODT)](https://gvaoberta.gva.es/auto/WSCONV/2021/Convenio%20UA_7224.odt) establecen un máximo de 30.000 € en la línea S8050000.

```js
display(archivoConvenios(convArchivo,convenios));
```

<details>
<summary>Consulta anterior del Registro de Convenios · incluye fichas sin importe</summary>

Datos de la descarga del 11 de diciembre de 2026 (${periodoAnual(convAnual)}). Incluyen convenios sin importe y faltan algunas fichas recuperadas en consultas posteriores. Esta serie se conserva por separado para poder reproducir el corte anterior.

```js
display(Inputs.table(d3.rollups(convAnual,(v)=>({n:d3.sum(v,d=>d.convenios),importe:d3.sum(v,d=>d.importe)}),d=>d.anio).map(([anio,r])=>({anio,...r})),{
  columns:["anio","n","importe"],header:{anio:"Firma",n:"Convenios del corte anterior",importe:"Importe del corte anterior"},
  format:{anio:String,n:num,importe:meur},sort:"anio",reverse:true,select:false,rows:8
}));
```

</details>

Ver también: [Indicadores de riesgo](./indicadores) · [Metodología y fuentes](./metodologia).
