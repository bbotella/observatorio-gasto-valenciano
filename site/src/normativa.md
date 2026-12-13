---
title: Normativa
toc: true
---

# Normativa aplicable

Las leyes y decretos que regulan la contratación, las subvenciones, el presupuesto, el control interno y la transparencia en la
Comunitat Valenciana. Cada indicador del observatorio cita el artículo en que se basa; aquí se pueden consultar y buscar.

```js
import {num, fecha} from "./components/fmt.js";
const normas = await FileAttachment("data/normas.json").json();
const articulos = await FileAttachment("data/articulos.json").json();
const resumen = await FileAttachment("data/resumen.json").json();
const porId = new Map(normas.map((d) => [d.id, d]));
const MATERIA = {contratacion: "Contratación", subvenciones: "Subvenciones", hacienda: "Hacienda y presupuesto", control: "Control y fiscalización",
  transparencia: "Transparencia", anticorrupcion: "Anticorrupción", regimen_local: "Régimen local", penal: "Penal", dana: "DANA",
  simplificacion: "Simplificación administrativa", acompanamiento: "Ley de acompañamiento", modificativa: "Modificativa"};
const etiquetaMateria = (m) => MATERIA[m] ?? m;
const enlaceArticulo = (a) => {
  const n = porId.get(a.n);
  return n?.url ? n.url + (a.b ? `#${a.b}` : "") : null;
};
const sinAcentos = (s) => (s ?? "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
const indice = articulos.map((a) => ({a, txt: sinAcentos(`${a.a} ${a.r} ${a.t}`)}));
```

<div class="note" label="Fuentes y cobertura">
Textos del <strong>BOE</strong> (legislación consolidada cuando existe; si no, el texto publicado en el diario, sin modificaciones posteriores)
y del <strong>DOGV</strong> para los decretos y decretos-ley del Consell. ${num(normas.length)} normas; ${num(resumen.articulos?.normas)} de ellas, divididas en
${num(resumen.articulos?.n)} artículos para el buscador. El buscador muestra los primeros 300 caracteres de cada artículo: el texto completo y vigente está siempre
en el enlace oficial.
</div>

## Normas

```js
const materias = [...new Set(normas.flatMap((d) => d.materia ?? []))].sort((a, b) => etiquetaMateria(a).localeCompare(etiquetaMateria(b)));
const filtroAmbito = view(Inputs.radio(new Map([["Todas", null], ["Estatales", "estatal"], ["Autonómicas (CV)", "autonomico"]]), {label: "Ámbito", value: null}));
const filtroMateria = view(Inputs.select(new Map([["Todas", null], ...materias.map((m) => [etiquetaMateria(m), m])]), {label: "Materia"}));
```

```js
const normasF = normas.filter((d) => (!filtroAmbito || d.ambito === filtroAmbito) && (!filtroMateria || d.materia?.includes(filtroMateria)));
display(Inputs.table(normasF, {
  columns: ["titulo", "ambito", "materia", "articulos", "diario", "url"],
  header: {titulo: "Norma", ambito: "Ámbito", materia: "Materia", diario: "Diario", articulos: "Artículos", url: "Texto oficial"},
  format: {
    ambito: (d) => d === "estatal" ? "Estatal" : "Autonómica",
    materia: (d) => (d ?? []).map(etiquetaMateria).join(", "),
    articulos: (d) => d ? num(d) : "—",
    url: (d) => d ? htl.html`<a href=${d} target=_blank rel=noopener>Abrir ↗</a>` : "—"
  },
  width: {titulo: 330, url: 95, ambito: 90, materia: 170, diario: 60, articulos: 75},
  rows: 15, select: false
}));
```

<details>
<summary>Qué cambian las disposiciones del Consell recogidas (decretos, decretos-ley y resoluciones del DOGV)</summary>

```js
display(htl.html`<div>${normas.filter((d) => d.diario === "DOGV" && d.cambio).map((d) => htl.html`
  <div class="card">
    <h3 style="margin-top:0"><a href=${d.url} target=_blank rel=noopener>${d.titulo}</a></h3>
    <p class="muted">${fecha(d.fecha)} · ${d.estado === "DEROGADA" ? "Derogada" : "Vigente"} · ${(d.materia ?? []).map(etiquetaMateria).join(", ")}</p>
    <p>${d.cambio}</p>
  </div>`)}</div>`);
```

</details>

## Buscar en el articulado

```js
const consulta = view(Inputs.text({label: "Buscar", placeholder: "p. ej. contrato menor, fraccionamiento, concesión directa…", submit: false, width: 420}));
const normaBusqueda = view(Inputs.select(new Map([["Todas las normas", null], ...normas.filter((d) => d.articulos).map((d) => [d.titulo.length > 90 ? d.titulo.slice(0, 88) + "…" : d.titulo, d.id])]), {label: "En", width: 420}));
```

```js
const palabras = sinAcentos(consulta).split(/\s+/).filter((w) => w.length > 1);
const resultados = palabras.length
  ? indice.filter(({a, txt}) => (!normaBusqueda || a.n === normaBusqueda) && palabras.every((w) => txt.includes(w))).map(({a}) => a)
  : [];
```

```js
const resaltar = (texto) => {
  if (!palabras.length) return texto;
  const plano = sinAcentos(texto);
  const marcas = [];
  for (const w of palabras) { let i = plano.indexOf(w); while (i >= 0) { marcas.push([i, i + w.length]); i = plano.indexOf(w, i + w.length); } }
  marcas.sort((x, y) => x[0] - y[0]);
  const partes = []; let pos = 0;
  for (const [i, j] of marcas) { if (i < pos) continue; partes.push(texto.slice(pos, i), htl.html`<mark>${texto.slice(i, j)}</mark>`); pos = j; }
  partes.push(texto.slice(pos));
  return partes;
};
display(!palabras.length
  ? htl.html`<p class="muted">Escribe una o varias palabras; se buscan en el número, el título y el comienzo de cada artículo, sin distinguir acentos ni mayúsculas.</p>`
  : htl.html`<p>${num(resultados.length)} artículos${resultados.length > 50 ? " (se muestran los 50 primeros)" : ""}.</p>
    ${resultados.slice(0, 50).map((a) => htl.html`<div class="card" style="margin:0.5rem 0">
      <div><a href=${enlaceArticulo(a)} target=_blank rel=noopener><strong>${a.a}${a.r ? `. ${a.r}` : ""}</strong></a></div>
      <div class="muted" style="font-size:0.85em">${porId.get(a.n)?.titulo ?? a.n}${a.s ? ` · ${a.s}` : ""}</div>
      <p style="margin:0.4rem 0 0">${resaltar(a.t)}</p>
    </div>`)}`);
```

Ver también: [Indicadores de riesgo](./indicadores), donde cada indicador enlaza al artículo que lo fundamenta · [Metodología y fuentes](./metodologia).
