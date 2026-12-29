---
title: Financiación de medios
toc: true
---

# Financiación pública de los medios de comunicación

<div class="warning" label="Cómo leer esta página">
Las administraciones pagan a los medios sobre todo con <strong>publicidad institucional</strong>, comprada casi siempre a través de una <strong>agencia de medios</strong>.
El reparto por medio se documenta por separado. Aquí se han convertido en datos los informes anuales de la Generalitat publicados en GVA Oberta.
La [Diputación de Alicante](https://abierta.diputacionalicante.es/informacion-economica-presupuestaria-y-estadistica/coste-de-las-campanas-de-publicidad-y-promocion-institucional/) también publica el desglose de sus campañas.
Esta página reúne esos datos, contratos (PLACSP y Registro de Contratos de la Generalitat) y ayudas (Base de Datos Nacional de Subvenciones).
Ningún dato de esta página prueba un trato de favor: son patrones que merecen revisión.
</div>

```js
import {leerParquet} from "./components/parquet.js";
import {div as bloqueEnlaces, links as relacionados} from "./components/ui.js";
display(bloqueEnlaces("ogv",relacionados(["./investigaciones#medios", "Reparto de campañas de Alicante →"],["./explorar", "Consultar una agencia o editora →"],["./estado", "Documentos de origen →"])));
```

<style>
.viz-root { --s1: #257de0; --s2: #f47230; --s3: #00b894; --s4: #f2a600; --s5: #ee7fac; --rule: #888888; }
@media (prefers-color-scheme: dark) {
  :root:where(:not([data-theme="light"])) .viz-root { --s1: #338ced; --s2: #e76624; --s3: #00a888; --s4: #d28e05; --s5: #e24d8b; --rule: #9c9c9c; }
}
</style>

```js
import {nf, pct, pct1, meur, ejeEur, fecha, num, enlace, pctSigno, periodoAnual} from "./components/fmt.js";
const resumen = leerParquet(FileAttachment("data/medios_resumen.parquet"));
const contratos = leerParquet(FileAttachment("data/medios_contratos.parquet"));
const receptores = leerParquet(FileAttachment("data/medios_receptores.parquet"));
const cambio = leerParquet(FileAttachment("data/medios_cambio_gobierno.parquet"));
const convs = leerParquet(FileAttachment("data/medios_ayudas_convocatorias.parquet"));
const mensual = leerParquet(FileAttachment("data/medios_mensual.parquet"));
const electoral = leerParquet(FileAttachment("data/medios_periodo_electoral.parquet"));
const concentracion = leerParquet(FileAttachment("data/medios_concentracion.parquet"));
const dineroAud = leerParquet(FileAttachment("data/medios_dinero_audiencia.parquet"));
const piArchivo = leerParquet(FileAttachment("data/pi_archivo.parquet"));
const piAcciones = leerParquet(FileAttachment("data/pi_acciones.parquet"));
const piMedios = leerParquet(FileAttachment("data/pi_medios.parquet"));
const piGrupos = leerParquet(FileAttachment("data/pi_grupos_anual.parquet"));
const piAud = leerParquet(FileAttachment("data/pi_audiencia.parquet"));
```

```js
const TIPOS = ["agencia", "medio", "exterior", "patrocinio", "otro"];
const ETQ = {agencia: "Agencias de medios", medio: "Medios (prensa, radio, TV, digitales)", exterior: "Publicidad exterior", patrocinio: "Patrocinios", otro: "Otros (creatividad, eventos, promoción)"};
const COLOR = {domain: TIPOS.map((t) => ETQ[t]), range: ["var(--s1)", "var(--s2)", "var(--s3)", "var(--s4)", "var(--s5)"]};
const AMB = {autonomica: "Generalitat y sector público autonómico", local: "Entidades locales", estatal_en_cv: "Órganos estatales en la CV"};
const res = Array.from(resumen, (d) => ({...d, anio: Number(d.anio), importe: Number(d.importe), n: Number(d.n)}));
```

## Cuánto y a quién

```js
const ambitoSel = view(Inputs.select(new Map([["Generalitat y sector público autonómico", "autonomica"], ["Entidades locales", "local"], ["Todas", null]]), {label: "Administración"}));
```

```js
const cont = res.filter((d) => d.via === "contratos" && (ambitoSel == null || d.ambito === ambitoSel) && d.anio >= 2019);
const coberturaCont = periodoAnual(cont);
const porTipo = d3.rollups(cont, (v) => d3.sum(v, (d) => d.importe), (d) => d.tipo_receptor);
const tot = d3.sum(porTipo, (d) => d[1]);
const ag = porTipo.find((d) => d[0] === "agencia")?.[1] ?? 0;
const me = porTipo.find((d) => d[0] === "medio")?.[1] ?? 0;
```

<div class="grid grid-cols-3">
  <div class="card"><h2>Publicidad, difusión y patrocinios (${coberturaCont})</h2><span class="big">${meur(tot)}</span></div>
  <div class="card"><h2>A través de agencias de medios</h2><span class="big">${meur(ag)}</span> <span class="muted">${pct.format(ag / tot)} del total</span></div>
  <div class="card"><h2>Directamente a medios</h2><span class="big">${meur(me)}</span> <span class="muted">${pct.format(me / tot)} del total</span></div>
</div>

<div class="card viz-root">

```js
const barras = d3.rollups(cont, (v) => d3.sum(v, (d) => d.importe), (d) => d.anio, (d) => d.tipo_receptor)
  .flatMap(([anio, xs]) => xs.map(([tipo, importe]) => ({anio, tipo: ETQ[tipo], orden: TIPOS.indexOf(tipo), importe})));
display(Plot.plot({
  marginLeft: 70, height: 320,
  x: {label: null, tickFormat: (d) => String(d)},
  y: {label: "Importe adjudicado (sin IVA)", tickFormat: ejeEur, grid: true},
  color: {...COLOR, legend: true},
  marks: [
    Plot.barY(barras, {x: "anio", y: "importe", fill: "tipo", order: (d) => d.orden, inset: 1, tip: {format: {importe: (d) => meur(d), orden: false}}}),
    Plot.ruleY([0])
  ]
}));
```

<p class="muted">Importe adjudicado por año y tipo de receptor. 2019 está incompleto: PLACSP no recoge todos los contratos menores de ese año. El último ejercicio disponible puede estar incompleto.</p>

</div>

**Lo que dicen los datos.** La Generalitat y su sector público gastan unos 10–15 M€ al año en agencias de medios (sobre todo Turisme Comunitat Valenciana y Presidencia).
Lo que reciben directamente los medios es poco (unos cientos de miles de euros al año), salvo en los ayuntamientos, que contratan con la prensa y las radios locales mediante contratos menores.
Una parte de lo clasificado como «otros» son campañas de promoción con aerolíneas (aeropuerto de Castellón), estrategias de marketing y producción de eventos.

En los ayuntamientos se repite un patrón: **decenas de contratos menores al mismo medio cada año**. Revisados a mano los tres casos de más importe:

- **Vila-real (2020–2022).** Hasta 262.000 € al año en menores con medios, sobre todo Mediterráneo y Radio Castellón:
  - cada «campaña de comunicación» con nombre propio es un contrato distinto;
  - 18 contratos se quedan justo por debajo de 15.000 € con IVA;
  - hay días con ocho a dieciséis adjudicaciones juntas (27-12-2021: 74.600 €).
  - Es un servicio continuado de publicidad institucional repartido en menores. Desde 2023 apenas constan contratos con medios y no aparece una licitación que los sustituya.
- **Borriana.** Unos 60.000–85.000 € al año, repartidos entre los medios locales en contratos pequeños por actos (fiestas, Navidad, efemérides), igual con el gobierno de antes y el de después de 2023. Una parte son anuncios que la ley obliga a publicar en prensa. Lo indicado sería un acuerdo marco por lotes.
- **Alzira (2020–2022).** Cientos de cuñas de radio de 50–300 € (Onda Cero, Ribera TV). Destaca en parte porque Alzira publica hasta las compras más pequeñas. En 2023 y 2024 casi no publica contratos menores.

Ninguno de estos casos prueba una irregularidad: es una forma de contratar que debería ser un contrato anual licitado (LCSP art. 99.2 y 118.2). El detalle está en la tabla final, con el filtro «Solo con alertas».

### Principales receptores

```js
const rec = Array.from(receptores, (d) => ({...d, ambito: AMB[d.ambito] ?? d.ambito, tipo: ETQ[d.tipo_receptor] ?? d.tipo_receptor}));
const busquedaRec = view(Inputs.search(rec, {placeholder: "Buscar medio o agencia…", columns: ["receptor"], format: (n) => `${nf.format(n)} receptores`}));
```

```js
display(Inputs.table(busquedaRec, {
  columns: ["receptor", "tipo", "ambito", "contratos", "ayudas", "total", "desde", "hasta"],
  header: {receptor: "Receptor", tipo: "Tipo", ambito: "Administración que paga", contratos: "Contratos", ayudas: "Ayudas", total: "Total", desde: "Desde", hasta: "Hasta"},
  format: {contratos: meur, ayudas: meur, total: meur, desde: String, hasta: String},
  width: {receptor: 300, tipo: 200, ambito: 220},
  sort: "total", reverse: true, rows: 15, select: false
}));
```

<div id="publicidad-institucional"></div>

## Reparto por medio de la publicidad de la Generalitat

Los informes anuales de publicidad institucional desglosan, para cada conselleria y entidad del sector público, el coste atribuido a **cada medio**
(cabecera, emisora, cadena, web, red social o soporte exterior), sin IVA. Incluye lo comprado a través de agencias.
Los informes disponibles cubren ${periodoAnual(gr)}. El reparto por ejercicio asciende a ${totalesPI}.
2023 mezcla los dos gobiernos (el Consell cambió en julio) y el informe no separa por fechas.

```js
const gr = Array.from(piGrupos, (d) => ({...d, anio: Number(d.anio)}));
const anios = [...new Set(gr.map((d) => d.anio))].sort();
const totalesPI = new Intl.ListFormat("es").format(anios.map(a => meur(d3.sum(gr.filter(d => d.anio === a), d => Number(d.importe))) + " en " + a));
const grupos = d3.rollups(gr, (v) => d3.sum(v, (d) => d.importe), (d) => d.grupo).sort((a, b) => b[1] - a[1]).map((d) => d[0]);
const tablaGr = grupos.map((g) => Object.fromEntries([["grupo", g], ...anios.map((a) => [a, gr.find((d) => d.grupo === g && d.anio === a)?.cuota ?? null])]));
display(Inputs.table(tablaGr, {
  columns: ["grupo", ...anios],
  header: Object.fromEntries([["grupo", "Grupo de comunicación"], ...anios.map((a) => [a, String(a)])]),
  format: Object.fromEntries(anios.map((a) => [a, (d) => d == null ? "—" : pct1.format(d)])),
  width: {grupo: 220, ...Object.fromEntries(anios.map(a => [a, 90]))}, rows: 22, select: false
}));
```

<p class="muted">Parte de cada grupo en el total del año. «Otros» reúne cientos de medios pequeños (prensa comarcal, televisiones locales, revistas, medios extranjeros de las campañas de turismo).</p>

<div id="acciones"></div>

### Campañas e inserciones con documento original

```js
import {tabla as tablaAcciones, consulta as consultaPI, param as parametroPI, direccion as direccionPI} from "./components/ui.js";
const accionesPI = Array.from(piAcciones, d => ({...d, anio: Number(d.anio), pagina: Number(d.pagina)}));
const edicionesPI = [...new Set(accionesPI.map(d => d.anio))].sort((a,b) => b-a);
const solicitadoPI = Number(parametroPI("ejercicioPI"));
const controlPI = Inputs.select(edicionesPI, {label: "Ejercicio del informe", format: String, value: edicionesPI.includes(solicitadoPI) ? solicitadoPI : edicionesPI[0]});
controlPI.addEventListener("input", () => direccionPI({ejercicioPI: controlPI.value}));
const ejercicioPI = view(controlPI);
```

```js
const seleccionPI = accionesPI.filter(d => d.anio === ejercicioPI);
const repartoPI = Array.from(piMedios).filter(d => Number(d.anio) === ejercicioPI && d.url);
const exactoPI = new Intl.NumberFormat("es-ES", {style: "currency", currency: "EUR", useGrouping: "always"});
const costePI = filas => d3.sum(filas, d => Math.round(d.importe * 100)) / 100;
const totalAcciones = costePI(seleccionPI);
const totalMedios = costePI(repartoPI);
const documentosPI = ["departamentos", "sector_publico"].map(sector => {
  const campanas = seleccionPI.filter(d => d.sector === sector);
  const medios = repartoPI.filter(d => d.sector === sector);
  return {sector: sector === "departamentos" ? "Consellerias" : "Sector público instrumental", acciones: costePI(campanas), medios: costePI(medios), diferencia: costePI(campanas) - costePI(medios), informe: campanas[0]?.url, reparto: medios[0]?.url};
});
display(bloqueEnlaces("ogv", tablaAcciones(documentosPI, [
  ["sector","Sector"], ["acciones","Acciones",exactoPI.format,"derecha"],
  ["medios","Medios",exactoPI.format,"derecha"],
  ["diferencia","Diferencia",exactoPI.format,"derecha"],
  ["informe","Informe de acciones",u => enlace(u,"PDF ↗")],
  ["reparto","Informe de medios",u => enlace(u,"PDF ↗")]
], {nombre:"Informes por sector " + ejercicioPI, buscar:false})));
```

En ${ejercicioPI} las **${num(seleccionPI.length)} acciones** suman **${exactoPI.format(totalAcciones)}** sin IVA. El desglose de ${num(repartoPI.length)} líneas por medio suma **${exactoPI.format(totalMedios)}**. La diferencia entre los dos informes es de ${exactoPI.format(totalAcciones - totalMedios)}. Cada importe se ha verificado por página. Los informes describen dos perspectivas del gasto y **no se suman**. Tampoco permiten atribuir a cada campaña qué cobró cada medio.

```js
display(bloqueEnlaces("ogv", tablaAcciones(seleccionPI, [
  ["organismo", "Organismo"], ["titulo", "Campaña o acción", null, "ancha"], ["tipo", "Tipo"],
  ["importe", "Sin IVA", exactoPI.format, "derecha"],
  ["url", "Original", (u,d) => enlace(u + "#page=" + d.pagina, "Pág. " + d.pagina + " ↗")],
], {extra: [["pagina", "Página"]], nombre: "Acciones de publicidad institucional " + ejercicioPI, limite: 6, placeholder: "Buscar una campaña, organismo o expediente…"})));
```

En Turisme, por ejemplo, el ${enlace("./medios?ejercicioPI=2025#acciones","informe de 2025")} detalla las campañas por lote y periodo del ${enlace("./explorar?q=TCV06%2F24","expediente TCV06/24")}. La adjudicación cubre varios periodos. El importe de la campaña recoge el coste comunicado para ese tramo.

### Dinero frente a audiencia, por soporte

Cada audiencia se compara con el dinero del mismo soporte que da el informe:
- **prensa en papel**, con los lectores diarios del EGM en la Comunitat (2022–2023);
- **radio**, con los oyentes del EGM (2023–2025);
- **prensa digital**, con los usuarios únicos de GfK DAM en la Comunitat (2025–2026).

La **razón** es la parte del dinero dividida por la parte de la audiencia dentro del grupo comparado: 1 es proporcional, 2 el doble. Las audiencias son de años concretos y se aplican a todo el periodo. [Fuentes, periodos y criterio de comparación](https://github.com/bbotella/observatorio-gasto-valenciano/blob/main/docs/analisis/medios.md#dinero-frente-a-audiencia-analysismedios_audienciaspy-14-12-2026).

```js
const pa = Array.from(piAud, (d) => ({...d, anio: Number(d.anio)}));
const TIPOS_AUD = new Map([["Radio (oyentes EGM)", "radio"], ["Prensa en papel (lectores EGM)", "prensa"], ["Prensa digital (usuarios GfK DAM)", "digital"]]);
const tipoAud = view(Inputs.radio(TIPOS_AUD, {value: "radio", label: "Soporte"}));
```

```js
const paT = pa.filter((d) => d.tipo === tipoAud);
const cabs = [...new Set(paT.map((d) => d.cabecera))];
const aniosA = [...new Set(paT.map((d) => d.anio))].sort();
const filasA = cabs.map((c) => {
  const v = paT.filter((d) => d.cabecera === c);
  return Object.fromEntries([["cabecera", c], ["audiencia", v[0].audiencia], ["cuota_audiencia", v[0].cuota_audiencia], ["anios_audiencia", v[0].anios_audiencia],
    ...aniosA.map((a) => [`r${a}`, v.find((d) => d.anio === a)?.ratio ?? null]), ...aniosA.map((a) => [`e${a}`, v.find((d) => d.anio === a)?.importe ?? null])]);
}).sort((a, b) => b.audiencia - a.audiencia);
const fmtR = (d) => d == null || !isFinite(d) ? "—" : d.toFixed(1).replace(".", ",");
display(Inputs.table(filasA, {
  columns: ["cabecera", "audiencia", "cuota_audiencia", ...aniosA.map((a) => `r${a}`), ...aniosA.map((a) => `e${a}`)],
  header: Object.fromEntries([["cabecera", "Medio"], ["audiencia", "Audiencia diaria en la CV"], ["cuota_audiencia", "Parte de la audiencia"], ...aniosA.map((a) => [`r${a}`, `Razón ${a}`]), ...aniosA.map((a) => [`e${a}`, `€ ${a}`])]),
  format: Object.fromEntries([["audiencia", num], ["cuota_audiencia", pct.format], ...aniosA.map((a) => [`r${a}`, fmtR]), ...aniosA.map((a) => [`e${a}`, meur])]),
  width: {cabecera: 220}, rows: 20, select: false
}));
```

**Lo que dicen los datos.**
- **Grandes medios.** En conjunto reciben en proporción a su audiencia: la razón suele estar entre 0,7 y 1,5 en todos los años.
- **Cambios de 2024** respecto de 2019–2022:
  - **Radio.** La SER pasa de una razón de 0,9–1,2 a 0,8 y Onda Cero sube a 1,4; COPE se mantiene en 1,0.
  - **Prensa en papel.** Las Provincias sube de 1,0–1,4 a 1,8. Mediterráneo (0,7) e Información (0,7) bajan.
  - **Digitales.**
    - ESdiario ya recibía 3–5 veces su parte de audiencia y en 2024 llega a 11 veces (172.000 €, sobre todo de Presidencia, Sanidad y Educación).
    - OKDiario pasa de nada en 2022 a 171.000 € en 2024 (razón 0,9).
    - elDiario.es cae de 151.000 € en 2022 a 20.000 € en 2024 (razón 0,1).
    - El Grupo Plaza recibe de forma sostenida más de lo que le correspondería por audiencia (razón 3–4 hasta 2023; 1,8 en 2024).
- **Límites.** Las audiencias digitales son de 2025–2026 y las de prensa de 2022–2023, así que la comparación de cada año es aproximada. Una razón alta no prueba favoritismo: hay campañas dirigidas a públicos concretos, y los informes no explican los criterios de reparto (Ley 12/2018, art. 8).

```js
const pm = Array.from(piMedios, (d) => ({...d, anio: Number(d.anio), original: d.url ? d.url + "#page=" + d.pagina : null, sector: d.sector === "sector_publico" ? "Sector público" : "Consellerias"}));
const busquedaPM = view(Inputs.search(pm, {placeholder: "Buscar medio, conselleria o entidad…", columns: ["medio", "cabecera", "grupo", "organismo"], format: (n) => `${nf.format(n)} líneas`}));
```

```js
display(Inputs.table(busquedaPM, {
  columns: ["anio", "organismo", "tipo", "medio", "grupo", "importe", "original"],
  header: {anio: "Año", organismo: "Conselleria o entidad", tipo: "Tipo", medio: "Medio o soporte", grupo: "Grupo", importe: "Importe sin IVA", original: "Documento"},
  format: {anio: String, importe: exactoPI.format, original: u => enlace(u, "PDF ↗")},
  width: {anio: 55, organismo: 280, tipo: 110, medio: 260, grupo: 150},
  sort: "importe", reverse: true, rows: 15, select: false
}));
```

<p class="muted">Los <a href="https://gvaoberta.gva.es/es/publicidad-y-promocion-institucional">informes de GVA Oberta</a> se publican en PDF. El desglose por medio cubre ${periodoAnual(gr)}. El enlace de cada fila lleva al informe original. Si el soporte identifica a una persona, se conserva la cabecera cuando consta. Los dos importes de cine y televisión sin cabecera de Igualtat completan el coste de sus acciones en 2019. El subtotal del Circuit Ricardo Tormo ya se reparte entre sus soportes y queda fuera de la suma.</p>

<div id="archivo-publicidad"></div>

### Archivo anterior a la serie anual

Las carpetas de [GVA Oberta](https://gvaoberta.gva.es/es/publicidad-y-promocion-institucional) combinan resúmenes, expedientes y materiales por campaña. La carpeta identifica dónde se publicó el fichero. Puede incluir campañas referidas a otro ejercicio. Se ofrecen por separado porque los formatos y el alcance cambian.

```js
const indicePI = Array.from(piArchivo, d => ({...d, carpeta: Number(d.carpeta)}))
  .sort((a,b) => b.carpeta - a.carpeta || a.titulo.localeCompare(b.titulo, "es"));
display(consultaPI(indicePI, [
  ["carpeta", "Carpeta", {url: "carpeta", todos: "Todas"}],
  ["formato", "Formato"]
], r => [tablaAcciones(r, [
  ["carpeta", "Carpeta", String],
  ["titulo", "Documento", null, "ancha"],
  ["formato", "Formato"],
  ["url", "Original", (u,d) => enlace(u,d.formato === "PDF" ? "Ver PDF ↗" : "Descargar ↗")]
], {nombre:"Archivo de publicidad institucional", limite: 5, extra: [["sha256","SHA-256"],["consulta","Fecha de consulta"],["paginas","Páginas"],["hojas","Hojas"]], placeholder: "Buscar informe o campaña…"})]));
```

## Antes y después del cambio de gobierno (Generalitat)

Media anual de lo adjudicado a cada receptor entre julio de 2019 y junio de 2023 y desde julio de 2023, y su cuota sobre el total de la Generalitat.
Un cambio de cuota no implica favoritismo: cambian las campañas, las agencias se adjudican por concurso y los contratos de varios años se registran de una vez.

```js
const cam = Array.from(cambio, (d) => ({...d, tipo: ETQ[d.tipo_receptor] ?? d.tipo_receptor}));
const soloMedios = view(Inputs.toggle({label: "Solo agencias y medios", value: true}));
```

```js
display(Inputs.table(cam.filter((d) => !soloMedios || ["agencia", "medio"].includes(d.tipo_receptor)), {
  columns: ["receptor", "tipo", "base_anual", "estudio_anual", "cuota_base", "cuota_estudio", "dif_cuota", "cambio"],
  header: {receptor: "Receptor", tipo: "Tipo", base_anual: "Media anual antes", estudio_anual: "Media anual después", cuota_base: "Cuota antes", cuota_estudio: "Cuota después", dif_cuota: "Cambio de cuota", cambio: "Situación"},
  format: {base_anual: meur, estudio_anual: meur, cuota_base: pct1.format, cuota_estudio: pct1.format, dif_cuota: (d) => `${d > 0 ? "+" : ""}${pct1.format(d)}`},
  width: {receptor: 230, tipo: 150, base_anual: 105, estudio_anual: 105, cuota_base: 80, cuota_estudio: 80, dif_cuota: 80, cambio: 80},
  layout: "auto",
  sort: "estudio_anual", reverse: true, rows: 15, select: false
}));
```

## Ayudas a medios de comunicación

La Generalitat convoca ayudas para el **fomento del valenciano en los medios de comunicación** (prensa, digitales, radio y televisión): hasta 2024 desde la Conselleria de Educación y, desde la convocatoria de 2026, desde la Conselleria de Presidencia.
Las ayudas nominativas a la Corporació Valenciana de Mitjans de Comunicació (À Punt) y el convenio con su sociedad aparecen también aquí.
El portal recoge las ayudas de la Base de Datos Nacional de Subvenciones (BDNS) de estos ejercicios (${periodoAnual(res.filter((d) => d.via === "ayudas"))}).

<div class="note" label="Ayudas al valenciano · convocatoria 879718">

La [convocatoria de 2026](https://dogv.gva.es/es/resultat-dogv?signatura=2026/323) cubre gastos del 20 de julio de 2024 al 31 de diciembre de 2025. En 2025 no hubo convocatoria propia. El [máximo definitivo](https://dogv.gva.es/es/resultat-dogv?signatura=2026/10609) subió de 1,75 a **2,5 M€**.

El DOGV publicó el 18 de diciembre de 2026 la [resolución de concesión](https://dogv.gva.es/es/resultat-dogv?signatura=2026/39644). El apartado 3 del anexo II recoge los importes individuales. La tabla suma las concesiones recogidas en la BDNS, sin añadir el máximo de la convocatoria.

${porConv.some((d) => String(d.num) === "879718") ? "La tabla ya incluye registros de esta convocatoria." : "En los datos cargados en el portal todavía no figuran concesiones de esta convocatoria."}
[Consultar la ficha de la BDNS](https://www.infosubvenciones.es/bdnstrans/GE/es/convocatorias/879718).
</div>

```js
const cv = Array.from(convs, (d) => ({...d, anio: Number(d.anio), importe: Number(d.importe)}));
const porConv = d3.rollups(cv, (v) => ({anio: v[0].anio, convocatoria: v[0].convocatoria, concedente: v[0].concedente, beneficiarios: v.length, importe: d3.sum(v, (d) => d.importe), max: d3.max(v, (d) => d.cuota)}), (d) => d.num_convocatoria)
  .map(([num, o]) => ({num, ...o})).sort((a, b) => a.anio - b.anio || b.importe - a.importe);
display(Inputs.table(porConv, {
  columns: ["anio", "convocatoria", "beneficiarios", "importe", "max"],
  header: {anio: "Año", convocatoria: "Convocatoria", beneficiarios: "Beneficiarios", importe: "Importe", max: "Mayor cuota de un beneficiario"},
  format: {anio: String, importe: meur, max: pct.format, beneficiarios: num},
  width: {anio: 60, convocatoria: 520}, rows: 12, select: false
}));
```

```js
const busquedaCv = view(Inputs.search(cv, {placeholder: "Buscar beneficiario…", columns: ["receptor", "convocatoria"], format: (n) => `${nf.format(n)} concesiones`}));
```

```js
display(Inputs.table(busquedaCv, {
  columns: ["anio", "receptor", "importe", "cuota", "convocatoria"],
  header: {anio: "Año", receptor: "Beneficiario", importe: "Importe", cuota: "Cuota en la convocatoria", convocatoria: "Convocatoria"},
  format: {anio: String, importe: meur, cuota: pct1.format},
  width: {anio: 60, receptor: 280, convocatoria: 420},
  sort: "importe", reverse: true, rows: 12, select: false
}));
```

## Publicidad en periodo electoral

Desde la convocatoria de unas elecciones hasta la votación, la LOREG (art. 50.2) prohíbe los actos financiados por los poderes públicos que aludan a sus logros,
y la Ley 29/2005 (art. 10) y la Ley 12/2018 de la Generalitat limitan la publicidad institucional en ese periodo.
Los contratos se muestran por su fecha de adjudicación o formalización: **no sabemos cuándo se emitió la campaña**, que puede ser anterior o posterior.
El gráfico muestra la publicidad (agencias, medios y exterior) por mes; las franjas son los periodos electorales.

<div class="card viz-root">

```js
const ELEC = [["2019-03-05", "2019-05-26", "Abr.–may. 2019"], ["2019-09-24", "2019-11-10", "Nov. 2019"], ["2023-04-04", "2023-07-23", "May.–jul. 2023"], ["2024-04-16", "2024-06-09", "Jun. 2024"]]
  .map(([a, b, t]) => ({a: new Date(a), b: new Date(b), t}));
const ambitoMes = view(Inputs.radio(new Map([["Generalitat", "autonomica"], ["Entidades locales", "local"]]), {value: "autonomica", label: "Administración"}));
```

```js
const mes = d3.rollups(Array.from(mensual).filter((d) => d.ambito === ambitoMes && ["agencia", "medio", "exterior"].includes(d.tipo_receptor)), (v) => d3.sum(v, (d) => Number(d.importe)), (d) => +d.mes)
  .map(([m, importe]) => ({mes: new Date(m), importe})).filter((d) => d.mes >= new Date("2019-01-01")).sort((a, b) => a.mes - b.mes);
display(Plot.plot({
  marginLeft: 70, height: 280,
  x: {label: null, type: "utc"},
  y: {label: "Importe por mes (sin IVA)", tickFormat: ejeEur, grid: true},
  marks: [
    Plot.rectX(ELEC, {x1: "a", x2: "b", fill: "var(--rule)", fillOpacity: 0.15}),
    Plot.text(ELEC, {x: "a", frameAnchor: "top", text: "t", dx: 2, textAnchor: "start", fill: "currentColor", fontSize: 10}),
    Plot.rectY(mes, {x: "mes", interval: "month", y: "importe", fill: "var(--s1)", inset: 1}),
    Plot.ruleY([0]),
    Plot.tip(mes, Plot.pointerX({x: "mes", y: "importe", title: (d) => `${d.mes.toLocaleDateString("es-ES", {month: "long", year: "numeric"})}\n${meur(d.importe)}`}))
  ]
}));
```

</div>

```js
const el = Array.from(electoral, (d) => ({...d, ambito: AMB[d.ambito] ?? d.ambito, tipo: ETQ[d.tipo_receptor]}));
const busquedaEl = view(Inputs.search(el, {placeholder: "Buscar órgano, receptor u objeto…", columns: ["organo", "receptor", "objeto", "eleccion"], format: (n) => `${nf.format(n)} contratos`}));
```

```js
display(Inputs.table(busquedaEl, {
  columns: ["eleccion", "fecha", "organo", "receptor", "importe", "objeto", "link"],
  header: {eleccion: "Elecciones", fecha: "Fecha", organo: "Órgano", receptor: "Receptor", importe: "Importe", objeto: "Objeto", link: "Ficha"},
  format: {fecha, importe: meur, link: (d) => enlace(d)},
  width: {eleccion: 200, fecha: 85, organo: 220, receptor: 220, objeto: 320, link: 70},
  sort: "importe", reverse: true, rows: 12, select: false
}));
```

<p class="muted">En la convocatoria de las autonómicas y locales de 2023, Turisme Comunitat Valenciana adjudicó el 26-4-2023 cuatro contratos de compra de medios (Havas, Zenith y Mediterránea de Medios, 1,2 M€) para difundir «valores» y cursos de la entidad. Por agregados, el peso de abril–mayo de 2023 en la publicidad de la Generalitat no destaca frente a otros años: en 2021 y 2025 fue mayor.</p>

## Dinero frente a audiencia (Generalitat)

Lo que la Generalitat y su sector público pagan **directamente** a cada medio por publicidad, comparado con su audiencia en la Comunitat Valenciana.
Este estudio compara los tres años completos anteriores y los tres posteriores al cambio de gobierno de 2023.
Solo se comparan medios del mismo tipo:
- **prensa:** lectores diarios del EGM, 2022–2023;
- **radio:** oyentes diarios del EGM, 2023–2025;
- **digitales:** usuarios únicos de GfK DAM, 2025–2026.

Una **razón** de 1 significa que el medio recibe la misma parte del dinero que de la audiencia; 2, el doble.

<div class="note" label="Límites importantes">

- **Solo es una parte del dinero.** La mayor parte de la publicidad de la Generalitat se compra a través de agencias y no sabemos a qué medio va. Aquí solo entra lo contratado directamente con el medio, que desde 2023 es muy poco.
- **Qué se excluye.** Las suscripciones y compras de ejemplares, que no son publicidad. También À Punt y RTVE, cuya financiación no depende de la audiencia.
- **Audiencias con huecos.** Las cifras públicas son incompletas: faltan años y, para los diarios, solo hay datos de toda la Comunitat en 2022–2023. Se usa la media de los años con dato. [Cobertura de las audiencias y sus límites](https://github.com/bbotella/observatorio-gasto-valenciano/blob/main/docs/analisis/medios.md#dinero-frente-a-audiencia-analysismedios_audienciaspy-14-12-2026).
- **Los ayuntamientos no se comparan.** Anuncian en los medios de su zona, y haría falta la audiencia de cada comarca.
</div>

```js
const da = Array.from(dineroAud, (d) => ({...d, tipo: {prensa: "Prensa", radio: "Radio", digital: "Digital", television: "Televisión"}[d.tipo_medio]}));
const anioCambio = 2023;
const periodosDA = new Map([[`${anioCambio - 3}–${anioCambio - 1}`, "antes"], [`${anioCambio + 1}–${anioCambio + 3}`, "despues"]]);
const periodoDA = view(Inputs.radio(periodosDA, {value: "antes", label: "Periodo"}));
```

```js
display(Inputs.table(da.filter((d) => d.periodo === periodoDA), {
  columns: ["tipo", "medios", "empresa", "audiencia", "anios_audiencia", "euros_anual", "euros_por_mil", "cuota_dinero", "cuota_audiencia", "ratio"],
  header: {tipo: "Tipo", medios: "Medio", empresa: "Empresa", audiencia: "Audiencia diaria en la CV", anios_audiencia: "Años con dato", euros_anual: "Euros al año", euros_por_mil: "€ por 1.000 de audiencia", cuota_dinero: "Parte del dinero", cuota_audiencia: "Parte de la audiencia", ratio: "Razón"},
  format: {audiencia: num, euros_anual: meur, euros_por_mil: (d) => d == null ? "—" : nf.format(Math.round(d)), cuota_dinero: (d) => d == null ? "—" : pct.format(d), cuota_audiencia: pct.format, ratio: (d) => d == null || !isFinite(d) ? "—" : d.toFixed(1).replace(".", ",")},
  width: {tipo: 70, medios: 130, empresa: 240},
  sort: "tipo", rows: 20, select: false
}));
```

**Lo que dicen los datos.**
- **Radio, 2020–2022.** La SER se llevó el 83 % de lo que la Generalitat pagó directamente a radios (189.000 € al año), con el 46 % de la audiencia.
  - La mayor parte son **patrocinios del «Congreso del Bienestar» de la propia Cadena SER**: 300.000 € de Presidencia y 175.000 € de Turisme.
  - COPE, segunda en audiencia (34 %), recibió el 3 %.
- **Radio, desde 2024.** El reparto se ajusta a la audiencia (SER 31 %, COPE 36 %, Onda Cero 33 %), pero sobre cantidades pequeñas: unos 14.000 € al año entre las tres.
- **Prensa.** Lo que reciben los diarios es proporcional a su audiencia en los dos periodos (razón entre 0,5 y 1,6). La cantidad cae de unos 125.000 € a unos 30.000 € al año.
- **Digitales.** Las cantidades directas son casi nulas.

## Concentración

Cuota del primer receptor y del primer grupo de comunicación (empresas con administradores o socios comunes en el BORME) sobre lo que paga cada administración en el año.
El índice de Herfindahl (IHH) va de 0 (gasto muy repartido) a 1 (un solo receptor).

```js
display(Inputs.table(Array.from(concentracion, (d) => ({...d, ambito: AMB[d.ambito] ?? d.ambito, tipo: ETQ[d.tipo_receptor]})), {
  columns: ["ambito", "anio", "tipo", "receptores", "importe", "primero", "cuota_primero", "cuota_primer_grupo", "hhi"],
  header: {ambito: "Administración", anio: "Año", tipo: "Tipo", receptores: "Receptores", importe: "Importe", primero: "Primer receptor", cuota_primero: "Su cuota", cuota_primer_grupo: "Cuota del primer grupo", hhi: "IHH"},
  format: {anio: String, importe: meur, cuota_primero: pct.format, cuota_primer_grupo: pct.format, hhi: (d) => d.toFixed(2), receptores: num},
  width: {ambito: 220, primero: 280}, rows: 12, select: false
}));
```

## Contratos con medios y agencias

Todos los contratos con agencias de medios, medios, publicidad exterior y patrocinios, con las alertas de los indicadores de contratos
(por ejemplo, <em>fraccionamiento</em>: varios contratos menores al mismo medio que en 12 meses superan el límite legal).

```js
const ct = Array.from(contratos, (d) => ({...d, ambito: AMB[d.ambito] ?? d.ambito, tipo: ETQ[d.tipo_receptor], fuente: d.fuente === "regcon" ? "Registro GVA" : "PLACSP"}));
const conAlertas = view(Inputs.toggle({label: "Solo con alertas", value: false}));
```

```js
const ctF = conAlertas ? ct.filter((d) => d.alertas) : ct;
const busquedaCt = view(Inputs.search(ctF, {placeholder: "Buscar órgano, receptor u objeto…", columns: ["organo", "receptor", "objeto"], format: (n) => `${nf.format(n)} contratos`}));
```

```js
display(Inputs.table(busquedaCt, {
  columns: ["fecha", "organo", "receptor", "tipo", "importe", "objeto", "alertas", "fuente", "link"],
  header: {fecha: "Fecha", organo: "Órgano", receptor: "Receptor", tipo: "Tipo", importe: "Importe", objeto: "Objeto", alertas: "Alertas", fuente: "Fuente", link: "Ficha"},
  format: {fecha, importe: meur, link: (d) => enlace(d), alertas: (d) => d ?? ""},
  width: {fecha: 85, organo: 220, receptor: 220, tipo: 160, objeto: 320, alertas: 200, fuente: 90, link: 70},
  rows: 15, select: false
}));
```

## Método y límites

- **Qué se cuenta.** Contratos con código CPV de publicidad o radio y televisión, o con un objeto de publicidad (inserciones, cuñas, campañas, compra de medios).
  A los medios se les suman los contratos de difusión pagada (suscripciones, coberturas, espacios, patrocinios).
- **Tipo de receptor.** Se deduce de la denominación (agencias conocidas, editoras, radios, televisiones) y, en las agencias que no están en la lista, del objeto del contrato.
  Puede haber errores; la tabla de receptores permite comprobarlos.
- **Fuentes.** PLACSP para todas las administraciones y el Registro de Contratos de la Generalitat (REGCON) para la Generalitat. Los contratos que están en ambas se cuentan una vez
  (mismo adjudicatario e importe con menos de 90 días de diferencia).
- **Cobertura.** Se publican las campañas de la Generalitat con informe disponible y el reparto por medio de la Diputación de Alicante. Las facturas completas de las agencias y las audiencias comparables para todos los ejercicios siguen sin estar disponibles en el portal. Las ayudas se limitan al periodo de la BDNS.

- **Privacidad.** No se muestran nombres de personas físicas (autónomos que venden publicidad o reciben ayudas).
