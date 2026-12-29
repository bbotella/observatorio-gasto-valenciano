---
title: Cargos y contexto político
toc: true
---

# Cargos y contexto político

<div class="warning" label="Alcance de los datos">
Aquí se consulta la composición de los gobiernos al inicio del mandato municipal, el historial de la Generalitat y las diputaciones y las reuniones de los grupos de interés. Las retribuciones de las alcaldías se muestran por cargo y ejercicio, sin identificar a las personas. El portal no ofrece un registro completo de retribuciones y declaraciones patrimoniales de altos cargos autonómicos. Una reunión o un cambio de gobierno, por sí solos, no acreditan un trato de favor.

</div>

```js
import {leerParquet} from "./components/parquet.js";
import {div as bloqueEnlaces, links as relacionados} from "./components/ui.js";
display(bloqueEnlaces("ogv",relacionados(["#presidencia", "Reales decretos de Presidencia →"],["#alcaldias", "Alcaldías y actas →"],["#viajes", "Agenda, viajes y obsequios →"],["#retribuciones", "Altos cargos en la ley de presupuestos →"],["./mapa?medida=ispa", "Retribuciones de alcaldías →"],["./contraste?vista=gobierno", "Cambios de gobierno →"],["./investigaciones#partidos", "Partidos y proveedores →"])));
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
import {meur, nf, pct, fecha, num, filas, MESES, periodoAnual} from "./components/fmt.js";
const municipios = filas(await leerParquet(FileAttachment("data/gobierno_municipal.parquet")));
const gobiernos = await FileAttachment("data/gobiernos.json").json();
const regia = filas(await leerParquet(FileAttachment("data/regia_anual.parquet")));
const regiaCargos = filas(await leerParquet(FileAttachment("data/regia_cargos.parquet")));
const lobby = filas(await leerParquet(FileAttachment("data/lobby_resumen.parquet")));
const resumen = await FileAttachment("data/resumen.json").json();
const efecto = filas(await leerParquet(FileAttachment("data/efecto_cambio_gobierno.parquet")));
const eventos = filas(await leerParquet(FileAttachment("data/efecto_cambio_gobierno_eventos.parquet")));
const periodoPanel = (fuente) => periodoAnual(eventos.filter((d) => d.fuente === fuente), "ejercicio");
const retrib = filas(await leerParquet(FileAttachment("data/retribuciones_puestos.parquet")));
const agendaEmp = filas(await leerParquet(FileAttachment("data/agenda_empresas.parquet")));
const agendaNC = filas(await leerParquet(FileAttachment("data/agenda_no_competitivos.parquet")));
const seguimiento = filas(await leerParquet(FileAttachment("data/seguimiento_cambio_gobierno.parquet")));
const leyenda = (items) => htl.html`<div class="leyenda">${items.map(([t, c]) => htl.html`<span style="--c:${c}">${t}</span>`)}</div>`;
const FAMILIAS = ["PP", "PSOE/PSPV", "Compromís", "EUPV/Podem", "Cs", "Vox", "Otros/locales"];
// Fechas «AAAA-MM» (mes conocido, día no) → «jul. 2023»
const mesAnio = (d) => d && d.length === 7 ? `${MESES[+d.slice(5)]} de ${d.slice(0, 4)}` : fecha(d);
// Desarrolla las abreviaturas de los cargos del registro de grupos de interés
const cargoLegible = (c) => {
  if (!c) return "—";
  let t = c === c.toUpperCase() ? c.charAt(0) + c.slice(1).toLowerCase() : c;
  return t.replace(/^SA\b/, "Secretaría Autonómica").replace(/^DG\b/i, "Dirección General").replace(/^Vice\b/, "Vicepresidencia")
    .replace(/\bCon\. /g, "Conselleria de ").replace(/\bInfr\. /g, "Infraestructuras, ").replace(/\bTerr\. /g, "Territorio ")
    .replace(/\bRec\.$/, "Recuperación").replace(/\bTransf\. /g, "Transformación ");
};
```

<div class="note" label="Fuentes y cobertura">
El <strong>Institut Cartogràfic Valencià</strong> identifica el partido de la alcaldía al principio de cada mandato. La serie no registra cambios posteriores. Los resultados electorales proceden de Dades Obertes y del BOE.
<strong>Generalitat y diputaciones</strong>: tabla curada a mano a partir del BOE, el DOGV y webs institucionales (algunos datos de socios, de prensa).
<strong>Grupos de interés</strong>: Registro de Grupos de Interés de la Generalitat (REGIA), ${num(resumen.regia?.n)} reuniones del
${fecha(resumen.regia?.desde)} al ${fecha(resumen.regia?.hasta)}; solo se muestran grupos que son personas jurídicas.
</div>

## Generalitat y diputaciones

```js
import {limiteGobierno} from "./components/legislaturas.js";
const actosPresidencia = filas(await leerParquet(FileAttachment("data/presidencia.parquet")));
const limiteConsell = limiteGobierno(gobiernos.generalitat, actosPresidencia);
const fechaCorte = new Date(actosPresidencia[0].ultima);
const tramos = [
  ...gobiernos.generalitat.map((d) => ({...d, limite: !d.hasta && limiteConsell, inst: "Generalitat (Consell)"})),
  ...Object.entries(gobiernos.diputaciones).flatMap(([k, v]) => v.map((d) => ({...d, inst: `Diputación de ${({alicante: "Alicante", valencia: "Valencia", castellon: "Castellón"})[k] ?? k}`})))
].map((d) => ({...d, ini: new Date(d.desde), fin: d.hasta ? new Date(d.hasta.length === 7 ? d.hasta + "-15" : d.hasta) : d.limite ? new Date(d.limite) : fechaCorte}))
 .filter((d) => d.fin >= new Date("2019-01-01"));
```

<div class="card viz-root">

```js
display(leyenda([["PP", "var(--series-1)"], ["PSOE/PSPV", "var(--series-2)"]]));
display(resize((width) => Plot.plot({
  width, height: 220, marginLeft: 170, marginRight: 10,
  x: {label: null, type: "time", domain: [new Date("2019-01-01"), fechaCorte]},
  y: {label: null, domain: ["Generalitat (Consell)", "Diputación de Alicante", "Diputación de Valencia", "Diputación de Castellón"]},
  color: {domain: ["PP", "PSOE/PSPV"], range: ["var(--series-1)", "var(--series-2)"]},
  marks: [
    Plot.barX(tramos, {x1: (d) => d.ini < new Date("2019-01-01") ? new Date("2019-01-01") : d.ini, x2: "fin", y: "inst", fill: "familia", inset: 3, rx: 3}),
    Plot.text(tramos.filter((d) => d.fin - Math.max(d.ini, new Date("2019-01-01")) > 300 * 864e5), {x: (d) => new Date(Math.max(d.ini, new Date("2019-01-01"))), y: "inst", text: (d) => d.presidente.split(" ").slice(0, 2).join(" "), dx: 6, textAnchor: "start", fill: "white", fontSize: 10}),
    Plot.ruleX([new Date("2023-07-01")], {stroke: "var(--rule)", strokeDasharray: "4,3"}),
    Plot.tip(tramos, Plot.pointer({x1: "ini", x2: "fin", y: "inst", title: (d) => `${d.inst}\n${d.presidente} (${d.partido})\n${fecha(d.ini)} – ${d.hasta ? fecha(d.fin) : "sin fecha de fin"}\n${d.gobierno}`}))
  ]
})));
```

La línea discontinua marca julio de 2023, inicio del periodo de estudio del observatorio. Cuando falta la fecha de fin, la barra llega hasta el corte de consulta salvo que conste un decreto posterior de Presidencia. Los partidos y apoyos proceden de una revisión manual y pueden haber cambiado.

```js
display(Inputs.table(tramos, {
  columns: ["inst", "presidente", "partido", "desde", "hasta", "gobierno", "fuente"],
  header: {inst: "Institución", presidente: "Presidencia", partido: "Partido", desde: "Desde", hasta: "Hasta", gobierno: "Gobierno", fuente: "Fuente"},
  format: {desde: mesAnio, hasta: (d) => d ? mesAnio(d) : "Sin fecha", fuente: (d) => d ? htl.html`<a href=${d} target=_blank rel=noopener>Fuente ↗</a>` : "—"},
  width: {inst: 150, presidente: 160, partido: 85, desde: 85, hasta: 100, gobierno: 330, fuente: 75},
  select: false
}));
```

</div>

<div id="presidencia"></div>

### Presidencia de la Generalitat en el BOE

El último sumario consultado es del ${fecha(actosPresidencia[0].ultima)}. Se indican la fecha del real decreto y la de su publicación. El ejercicio del cargo puede comenzar o terminar en otra fecha. Para comprobar los efectos de cada acto, abre el texto oficial.

```js
import {tabla as tablaBOE, oficial as fuenteBOE, nota as notaBOE} from "./components/ui.js";
if (limiteConsell) display(bloqueEnlaces("ogv", notaBOE("Hay un acto posterior al último gobierno documentado. El gráfico se detiene en ese decreto hasta que se revisen los partidos y los apoyos.")));
display(bloqueEnlaces("ogv",tablaBOE(actosPresidencia, [
  ["movimiento", "Acto"],
  ["decreto", "Real decreto", (v, f) => fuenteBOE(f.url, v)],
  ["firma", "Fecha del decreto", fecha],
  ["publicacion", "Publicación", fecha],
  ["signatura", "Referencia del BOE"]
], {nombre:"Nombramientos y ceses de la Presidencia de la Generalitat", buscar:false, extra:[["url","Texto en el BOE"],["ultima","Último sumario consultado"]]})));
```

<div id="alcaldias"></div>

## Alcaldías al inicio del mandato

Selecciona una elección para ver qué partido obtuvo la alcaldía y consultar la página del BOE con los resultados de tu municipio. El [mapa electoral del ICV](https://dadesobertes.gva.es/es/dataset/mapa-electoral-municipal-de-la-comunitat-valenciana-partidos-gobernantes-al-inicio-legislatura) agrupa varias listas locales como «OTROS». Si este código se repite en dos elecciones, no se puede saber si continúa la misma lista.

```js
import {alcaldias} from "./components/alcaldias.js";
display(await alcaldias());
```

## Comparación de los mandatos de 2019 y 2023

El análisis de la contratación que sigue compara estos dos mandatos. Las estimaciones de mayoría se calcularon con los votos por candidatura de Dades Obertes. El contraste con las actas se puede consultar arriba.

```js
const cuenta = (anio) => d3.rollup(municipios, (v) => v.length, (d) => d[`familia_${anio}`]);
const c19 = cuenta(2019), c23 = cuenta(2023);
const familias = FAMILIAS.filter((f) => c19.has(f) || c23.has(f));
const barrasFam = familias.flatMap((f) => [{familia: f, anio: "2019", n: c19.get(f) ?? 0}, {familia: f, anio: "2023", n: c23.get(f) ?? 0}]);
const cambios = municipios.filter((d) => d.familia_2019 && d.familia_2023 && d.familia_2019 !== d.familia_2023);
```

<div class="grid grid-cols-3">
  <div class="card"><h2>Municipios</h2><span class="big">${num(municipios.length)}</span></div>
  <div class="card"><h2>Cambiaron de color en 2023</h2><span class="big">${num(cambios.length)}</span><p class="muted">${pct.format(cambios.length / municipios.length)} de los ayuntamientos</p></div>
  <div class="card"><h2>Población gobernada por el PP en 2023</h2><span class="big">${pct.format(d3.sum(municipios.filter((d) => d.familia_2023 === "PP"), (d) => d.poblacion) / d3.sum(municipios, (d) => d.poblacion))}</span><p class="muted">frente al ${pct.format(d3.sum(municipios.filter((d) => d.familia_2019 === "PP"), (d) => d.poblacion) / d3.sum(municipios, (d) => d.poblacion))} en 2019</p></div>
</div>

<div class="grid grid-cols-2">
<div class="card viz-root">

### Alcaldías por familia política

```js
display(leyenda([["Legislatura 2019", "var(--series-1)"], ["Legislatura 2023", "var(--series-2)"]]));
display(resize((width) => Plot.plot({
  width, height: 30 + familias.length * 46, marginLeft: 100, marginRight: 40,
  x: {label: "Ayuntamientos", grid: true},
  y: {domain: ["2019", "2023"], axis: null},
  fy: {domain: familias, label: null},
  marks: [
    Plot.barX(barrasFam, {x: "n", y: "anio", fy: "familia", fill: (d) => d.anio === "2019" ? "var(--series-1)" : "var(--series-2)", rx2: 3, insetTop: 1, insetBottom: 1}),
    Plot.text(barrasFam, {x: "n", y: "anio", fy: "familia", text: (d) => nf.format(d.n), dx: 5, textAnchor: "start", fill: "currentColor", fontSize: 10}),
    Plot.ruleX([0]),
    Plot.tip(barrasFam, Plot.pointer({x: "n", y: "anio", fy: "familia", title: (d) => `${d.familia} · ${d.anio}\n${nf.format(d.n)} alcaldías`}))
  ]
})));
```

</div>
<div class="card">

### De qué a qué cambiaron (2019 → 2023)

```js
const flujos = d3.rollups(cambios, (v) => v.length, (d) => d.familia_2019, (d) => d.familia_2023)
  .flatMap(([de, as]) => as.map(([a, n]) => ({de, a, n}))).sort((x, y) => y.n - x.n);
display(Inputs.table(flujos, {
  columns: ["de", "a", "n"], header: {de: "Gobernaba en 2019", a: "Gobierna en 2023", n: "Ayuntamientos"},
  width: {de: 140, a: 140, n: 100}, rows: 12, select: false
}));
```

</div>
</div>

<div class="card">

```js
const soloCambios = view(Inputs.toggle({label: "Solo municipios que cambiaron", value: false}));
```

```js
const busquedaMun = view(Inputs.search(municipios.filter((d) => !soloCambios || cambios.includes(d)), {format: (n) => `${n.toLocaleString("es-ES")} resultados`, placeholder: "Buscar municipio o comarca…", columns: ["municipio", "comarca"]}));
```

```js
display(Inputs.table(busquedaMun, {
  columns: ["municipio", "poblacion", "partido_2019", "partido_2023", "mayoria_absoluta_2023", "gobierna_mas_votada_2023", "comarca", "provincia"],
  header: {municipio: "Municipio", comarca: "Comarca", provincia: "Provincia", poblacion: "Población", partido_2019: "Alcaldía 2019", partido_2023: "Alcaldía 2023", mayoria_absoluta_2023: "Mayoría absoluta (2023)", gobierna_mas_votada_2023: "Gobierna la lista más votada (2023)"},
  format: {poblacion: num, mayoria_absoluta_2023: (d) => d == null ? "—" : d ? "Sí" : "No", gobierna_mas_votada_2023: (d) => d == null ? "—" : d ? "Sí" : "No"},
  width: {municipio: 160, comarca: 140, provincia: 110, poblacion: 80, partido_2019: 100, partido_2023: 100, mayoria_absoluta_2023: 120, gobierna_mas_votada_2023: 160},
  sort: "poblacion", reverse: true, rows: 15, select: false
}));
```

«OTROS» agrupa listas locales e independientes. En los municipios de hasta 250 habitantes (listas abiertas) el reparto de concejales es aproximado.

</div>

## ¿Cambió la gestión municipal tras las elecciones de 2023?

Se compara cómo evolucionan, antes y después de 2023, los ayuntamientos donde cambió el partido de la alcaldía frente a los que no cambiaron
(método de «diferencias en diferencias»). El modelo tiene en cuenta las características fijas de cada ayuntamiento, la evolución de cada año
en municipios de tamaño parecido y si el municipio fue afectado por la DANA.

Cada punto es la diferencia adicional, en puntos porcentuales, respecto a los ayuntamientos sin cambio. La barra es el margen de error
(intervalo de confianza del 95 %). **Si la barra cruza el cero, la diferencia no se distingue del azar.**

```js
const RES = {aco: "Acuerdos contrarios a reparos", ofp: "Omisión de fiscalización previa", oferta_unica: "Licitaciones con oferta única", negociado: "Negociado sin publicidad", peso_menores: "Peso de los contratos menores", fraccionamiento: "Menores con posible fraccionamiento"};
const GRP = {post_a_pp: "Pasa a gobernar el PP", post_desde_pp: "El PP pierde la alcaldía", post_otro_cambio: "Otro cambio de partido"};
const efectos = efecto.filter((d) => d.especificacion === "post_2023" && GRP[d.termino])
  .map((d) => ({...d, res: RES[d.resultado], grupo: GRP[d.termino], lo: d.coef - 1.96 * d.ee, hi: d.coef + 1.96 * d.ee}));
```

<div class="card viz-root">

```js
display(resize((width) => Plot.plot({
  width, height: 600, marginLeft: 180, marginRight: 20, marginTop: 24,
  x: {label: "Diferencia respecto a ayuntamientos sin cambio (puntos porcentuales)", grid: true, tickFormat: (d) => `${d > 0 ? "+" : ""}${Math.round(d * 100)}`},
  y: {label: null, domain: Object.values(GRP)},
  fy: {label: null, domain: Object.values(RES), padding: 0.3, axis: null},
  marks: [
    Plot.ruleX([0], {stroke: "var(--rule)"}),
    Plot.text(Object.values(RES), {fy: (d) => d, text: (d) => d, frameAnchor: "top-left", dy: -12, fontWeight: 600, fontSize: 11, fill: "currentColor"}),
    Plot.ruleY(efectos, {fy: "res", y: "grupo", x1: "lo", x2: "hi", stroke: "var(--series-1)", strokeWidth: 2}),
    Plot.dot(efectos, {fy: "res", y: "grupo", x: "coef", fill: "var(--series-1)", stroke: "var(--theme-background)", strokeWidth: 2, r: 5}),
    Plot.tip(efectos, Plot.pointer({fy: "res", y: "grupo", x: "coef", title: (d) => `${d.res}\n${d.grupo}: ${d.coef > 0 ? "+" : ""}${(d.coef * 100).toFixed(1).replace(".", ",")} puntos\nMargen (IC 95 %): ${(d.lo * 100).toFixed(1).replace(".", ",")} a ${(d.hi * 100).toFixed(1).replace(".", ",")} · p = ${d.p_valor.toFixed(2).replace(".", ",")}\n${num(d.n_ayuntamientos)} ayuntamientos`}))
  ]
})));
```

</div>

- **Reparos.** La Sindicatura de Comptes indica si el ayuntamiento comunicó acuerdos contrarios a reparos u omisiones de fiscalización ese año.
- **Contratación.** Las proporciones se calculan con los contratos del propio ayuntamiento publicados en la Plataforma de Contratación.
- **Comparación anual.** Además del efecto conjunto del gráfico, se estima cada ejercicio respecto a **2022**. Hay estimaciones para la Sindicatura de Comptes (${periodoPanel("sindicatura")}) y para la Plataforma de Contratación (${periodoPanel("placsp")}).
- **Vigilancia automática:** en cada actualización se comprueba si algún efecto es significativo dos años seguidos con el mismo signo (un año suelto es esperable por azar). ${(() => { const p = seguimiento.filter((d) => d.persistente); return p.length ? htl.html`<strong>Efectos persistentes:</strong> ${p.map((d) => `${RES[d.resultado] ?? d.resultado} (${(GRP[`post_${d.grupo}`] ?? d.grupo).toLowerCase()}: ${String(d.anios_significativos).replaceAll(",", ", ").replace(/,  /g, ", ")})`).join("; ")}.` : "Ahora mismo no hay ninguno."; })()}
- El partido es el del inicio de la legislatura, así que no se recogen las mociones de censura. [Cómo se estima el efecto de un cambio de gobierno](https://github.com/bbotella/observatorio-gasto-valenciano/blob/main/docs/analisis/cambio_gobierno.md).

## Grupos de interés (REGIA)

Desde 2022 los altos cargos de la Generalitat deben registrar sus reuniones con grupos de interés. Una reunión es una actividad legal
y, a menudo, necesaria; registrarla es precisamente lo que permite la transparencia.

<div class="grid grid-cols-2">
<div class="card viz-root">

### Reuniones registradas por año

```js
display(resize((width) => Plot.plot({
  width, height: 240, marginLeft: 50,
  x: {label: null, tickFormat: "d", type: "band"},
  y: {label: "Reuniones", grid: true},
  marks: [
    Plot.barY(regia, {x: "anio", y: "reuniones", fill: "var(--series-1)", rx2: 4, insetLeft: 14, insetRight: 14}),
    Plot.text(regia, {x: "anio", y: "reuniones", text: (d) => nf.format(d.reuniones), dy: -8, fill: "currentColor"}),
    Plot.ruleY([0]),
    Plot.tip(regia, Plot.pointerX({x: "anio", y: "reuniones", title: (d) => `${d.anio}\n${nf.format(d.reuniones)} reuniones\n${nf.format(d.grupos)} grupos distintos (personas jurídicas)`}))
  ]
})));
```

El año en curso está incompleto. El crecimiento refleja sobre todo que cada vez más cargos registran sus reuniones.

</div>
<div class="card">

### Cargos con más reuniones registradas

```js
display(Inputs.table(regiaCargos, {
  columns: ["cargo", "reuniones"], header: {cargo: "Cargo (puesto)", reuniones: "Reuniones"},
  format: {cargo: cargoLegible, reuniones: num}, width: {reuniones: 80}, rows: 10, select: false
}));
```

</div>
</div>

<div class="card">

### Grupos que se reunieron y después obtuvieron contratos o ayudas

Para cada grupo, contratos del Registro de la Generalitat y ayudas de la BDNS (sin programas masivos) adjudicados en los 365 días siguientes a
una reunión registrada. **Coincidir en el tiempo no implica relación causal**: muchos son laboratorios farmacéuticos cuyos negociados sin publicidad
se deben a la exclusividad del medicamento (art. 168 LCSP). «Sin relación previa»: el grupo no tenía contratos ni ayudas de la Generalitat desde 2019
antes de su primera reunión.

```js
const busquedaLobby = view(Inputs.search(lobby, {format: (n) => `${n.toLocaleString("es-ES")} resultados`, placeholder: "Buscar grupo o NIF…", columns: ["grupo", "nif"]}));
```

```js
display(Inputs.table(busquedaLobby, {
  columns: ["grupo", "n_reuniones", "contratos_posteriores", "importe_contratos", "no_competitivos", "ayudas_posteriores", "importe_ayudas", "sin_relacion_previa", "primera_reunion", "nif"],
  header: {grupo: "Grupo", nif: "NIF", n_reuniones: "Reuniones", primera_reunion: "Primera reunión", contratos_posteriores: "Contratos después", importe_contratos: "Importe de esos contratos", no_competitivos: "Contratos no competitivos", ayudas_posteriores: "Ayudas después", importe_ayudas: "Importe de las ayudas", sin_relacion_previa: "Sin relación previa"},
  format: {primera_reunion: fecha, importe_contratos: meur, importe_ayudas: meur, contratos_posteriores: num, ayudas_posteriores: num, no_competitivos: num, n_reuniones: num, sin_relacion_previa: (d) => d ? "Sí" : ""},
  width: {grupo: 240, nif: 95, n_reuniones: 80, primera_reunion: 110, contratos_posteriores: 120, importe_contratos: 160, no_competitivos: 160, ayudas_posteriores: 110, importe_ayudas: 150, sin_relacion_previa: 130},
  sort: "importe_contratos", reverse: true, rows: 15, select: false
}));
```

</div>

## Retribuciones

### Altos cargos en la ley de presupuestos

Las leyes del DOGV permiten consultar la cuantía anual por categoría, sin trienios ni complementos personales. La Presidencia, las vicepresidencias, las consellerias y las secretarías autonómicas reciben doce mensualidades. En subsecretarías y direcciones generales se añaden dos pagas extra de un mes de sueldo base. Las cifras no permiten saber cuánto cobró una persona durante el año.

```js
import {leyes} from "./components/retribuciones.js";
display(await leyes(ac));
```

### Tablas de GVA Oberta

Esta serie procede de las tablas y resoluciones de GVA Oberta disponibles en el Observatorio. Recoge altos cargos, personal directivo de sanidad y personal eventual. Para el personal directivo de fondos europeos solo consta el máximo, equivalente al de dirección general.

```js
const TIPO_R = {alto_cargo: "Altos cargos", directivo_sanidad: "Directivos de sanidad", eventual: "Personal eventual", fondos_europeus: "Directivos de fondos europeos"};
import {tramosAnuales} from "./components/modelo.js";
const ac = tramosAnuales(retrib.filter((d) => d.tipo === "alto_cargo"), "puesto");
```

<div class="card viz-root">

### Altos cargos: retribución anual por categoría

```js
display(resize((width) => Plot.plot({
  width, height: 260, marginLeft: 60, marginRight: width < 500 ? 18 : 150,
  x: {label: null, tickFormat: "d", ticks: Math.max(2, Math.floor(width / 72))},
  y: {label: "€ al año", grid: true, tickFormat: (d) => nf.format(d)},
  color: {legend: false},
  marks: [
    Plot.dot(ac, {x: "anio", y: "retribucion_anual", fill: "var(--series-1)", r: 2.5}),
    Plot.lineY(ac, {x: "anio", y: "retribucion_anual", z: "tramo", stroke: "var(--series-1)", strokeOpacity: (d) => d.puesto.startsWith("President") ? 1 : 0.55, strokeWidth: 2}),
    Plot.text(ac.filter((d) => width >= 500 && /^President|^Director/.test(d.puesto)), Plot.selectLast({x: "anio", y: "retribucion_anual", z: "puesto", text: "puesto", dx: 6, textAnchor: "start", fontSize: 10, fill: "currentColor"})),
    Plot.tip(ac, Plot.pointer({x: "anio", y: "retribucion_anual", title: (d) => `${d.puesto} · ${d.anio}\n${nf.format(Math.round(d.retribucion_anual))} € al año`}))
  ]
})));
```

Entre la Presidencia y las direcciones generales aparecen, casi superpuestas, las líneas de vicepresidencias y consellerias, secretarías autonómicas y subsecretarías. Los puntos corresponden a ejercicios con tabla disponible. Una interrupción en la línea indica que falta una tabla.

</div>
<div class="card">

### Detalle por puesto

```js
const tipoR = view(Inputs.select(new Map(Object.entries(TIPO_R).map(([k, v]) => [v, k])), {label: "Colectivo"}));
```

```js
display(Inputs.table(retrib.filter((d) => d.tipo === tipoR), {
  columns: ["anio", "organismo", "puesto", "grupo_nivel", "retribucion_anual", "retribucion_tipo"],
  header: {anio: "Año", organismo: "Organismo", puesto: "Puesto", grupo_nivel: "Grupo/nivel", retribucion_anual: "€ al año", retribucion_tipo: "Tipo"},
  format: {anio: String, retribucion_anual: (d) => d == null ? "—" : nf.format(Math.round(d)), grupo_nivel: (d) => d ?? "—", retribucion_tipo: (d) => d === "tope" ? "Máximo" : "Tabla"},
  width: {anio: 50, organismo: 260, puesto: 300, grupo_nivel: 90, retribucion_anual: 90, retribucion_tipo: 70},
  sort: "anio", reverse: true, rows: 10, select: false
}));
```

<p class="muted">Tipo «Máximo»: solo consta el tope retributivo, no la tabla del puesto.</p>

</div>

<div id="viajes"></div>

## Agenda, viajes y obsequios de altos cargos

```js
import {adac} from "./components/adac.js";
display(await adac());
```

## Agenda de los altos cargos y empresas

Este cruce usa las fichas individuales de agenda descargadas el 11 de diciembre de 2026, con actividad desde julio de 2023. El recuento agregado de arriba procede de una descarga posterior y también incluye la legislatura anterior.
Aquí se buscan las **empresas mencionadas en esos actos** («Reunión con…», «Visita a…») y lo que después contrataron o recibieron
**de la misma conselleria** en los 365 días siguientes. Completa el registro de grupos de interés: muchas reuniones con empresas no figuran en él.
Reunirse con empresas es parte normal de la gestión; la secuencia interesa sobre todo cuando el contrato posterior no fue competitivo
(negociado, emergencia, adjudicación directa o menor).

```js
const busquedaAg = view(Inputs.search(agendaEmp, {format: (n) => `${n.toLocaleString("es-ES")} empresas`, placeholder: "Buscar empresa o conselleria…", columns: ["empresa", "consellerias"]}));
```

<div class="card">

```js
display(Inputs.table(busquedaAg, {
  columns: ["empresa", "reuniones", "contratos", "importe_contratos", "contratos_no_competitivos", "importe_no_competitivo", "ayudas", "importe_ayudas", "consellerias", "cargos", "primera_reunion"],
  header: {empresa: "Empresa", reuniones: "Actos en la agenda", cargos: "Altos cargos", consellerias: "Conselleria(s)", primera_reunion: "Primer acto", contratos: "Contratos posteriores*", importe_contratos: "Importe", contratos_no_competitivos: "No competitivos", importe_no_competitivo: "Importe no competitivo", ayudas: "Ayudas posteriores*", importe_ayudas: "Importe de las ayudas"},
  format: {primera_reunion: fecha, importe_contratos: meur, importe_no_competitivo: meur, importe_ayudas: meur, reuniones: num, cargos: num, contratos: num, contratos_no_competitivos: num, ayudas: num},
  width: {empresa: 220, reuniones: 130, cargos: 90, consellerias: 220, primera_reunion: 90, contratos: 160, importe_contratos: 90, contratos_no_competitivos: 120, importe_no_competitivo: 170, ayudas: 150, importe_ayudas: 150},
  sort: "importe_contratos", reverse: true, rows: 15, select: false
}));
```

<p class="muted">* De la misma conselleria, en los 365 días siguientes a un acto con la empresa. Los grandes proveedores sanitarios (farmacéuticas, material médico)
acumulan miles de contratos de suministro con los hospitales, que no tienen por qué guardar relación con la reunión. La identificación de la empresa en el título
del acto es automática y puede confundir nombres genéricos (p. ej. «Valencia Sur», que es también un área sanitaria).</p>

</div>

<div class="card">

### Contratos no competitivos tras un acto con la empresa

Revisadas a mano las 394 filas de la versión anterior (diciembre de 2026), se han quitado las que no aportaban: las líneas de pedido de catálogo de menos de 3.000 € (sobre todo farmacia hospitalaria), las ayudas de convocatorias regladas y las menciones que no eran la empresa (por ejemplo «obras de dragado» o «Viajes El Corte Inglés»). La columna «Posible explicación» señala los casos con una explicación alternativa evidente; no los descarta.

```js
display(Inputs.table(agendaNC, {
  columns: ["fecha_acto", "empresa", "importe", "fecha", "dias", "procedimiento", "contexto", "titulo", "objeto", "cargo"],
  header: {contexto: "Posible explicación", fecha_acto: "Fecha del acto", cargo: "Cargo", titulo: "Título del acto", empresa: "Empresa", fecha: "Adjudicación", dias: "Días después", procedimiento: "Procedimiento", objeto: "Objeto del contrato", importe: "Importe"},
  format: {fecha_acto: fecha, fecha: fecha, importe: meur, procedimiento: (d) => d ?? "—", contexto: (d) => d ?? "—"},
  width: {fecha_acto: 100, cargo: 200, titulo: 260, empresa: 180, fecha: 95, dias: 95, procedimiento: 150, objeto: 280, importe: 85, contexto: 220},
  sort: "importe", reverse: true, rows: 12, select: false
}));
```

</div>

Ver también: [Contratos](./contratos) · [Subvenciones](./subvenciones) · [Metodología y fuentes](./metodologia).
