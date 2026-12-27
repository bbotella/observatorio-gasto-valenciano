---
title: Indicadores de riesgo
toc: false
---

# Indicadores de riesgo

<div class="warning" label="Cómo leer esta página">
Un indicador señala un patrón que <strong>merece revisión</strong>: no prueba ninguna irregularidad.
Muchas alertas tienen explicaciones legítimas (una urgencia real, un mercado con un solo proveedor…).
Cada contrato enlaza a su ficha oficial en la Plataforma de Contratación del Sector Público.
</div>

```js
import {leerParquet} from "./components/parquet.js";
import {div as bloqueEnlaces, links as relacionados, param, direccion} from "./components/ui.js";
display(bloqueEnlaces("ogv",relacionados(["./contraste", "Validación con la Sindicatura →"],["./contraste?vista=menores", "Contratos menores →"],["./servicios", "Costes atípicos →"],["./estado", "Calidad de las fuentes →"])));
```

```js
const meta = FileAttachment("data/meta.json").json();
const defs = leerParquet(FileAttachment("data/indicadores.parquet"));
const resumen = leerParquet(FileAttachment("data/alertas_resumen.parquet"));
const organos = leerParquet(FileAttachment("data/organos.parquet"));
const contratos = leerParquet(FileAttachment("data/contratos_alertas.parquet"));
const fracVinc = leerParquet(FileAttachment("data/fraccionamiento_vinculadas.parquet"));
const redesOrg = leerParquet(FileAttachment("data/redes_organos.parquet"));
const lotesVinc = leerParquet(FileAttachment("data/lotes_vinculadas.parquet"));
const subvVinc = leerParquet(FileAttachment("data/subvenciones_vinculadas.parquet"));
const benford = leerParquet(FileAttachment("data/benford.parquet"));
const anomalias = leerParquet(FileAttachment("data/anomalias_contratos.parquet"));
```

```js
import {nf, eur, pct, fecha, num, meur, ETIQUETA_IND, aniosDisponibles} from "./components/fmt.js";
const def = new Map(Array.from(defs, (d) => [d.indicador, d]));
const nombre = (cod) => def.get(cod)?.descripcion ?? cod;
const etiqueta = (cod) => ETIQUETA_IND[cod] ?? nombre(cod);
const PERIODOS = new Map([["Todos", null], ["Periodo de estudio (desde julio de 2023)", "estudio"], ["Línea base (2019 – junio de 2023)", "linea_base"]]);
const AMBITOS = new Map([["Todos", null], ["Generalitat y sector público autonómico", "autonomica"], ["Entidades locales", "local"], ["Órganos estatales con sede en la CV", "estatal_en_cv"]]);
```

```js
const periodo = view(Inputs.select(PERIODOS, {label: "Periodo", value: param("periodo")}));
const ambito = view(Inputs.select(AMBITOS, {label: "Administración", value: param("ambito")}));
```

```js
const porAmbito = (d) => !ambito || d.ambito === ambito;
const porPeriodo = (d) => porAmbito(d) && (!periodo || d.periodo === periodo);
const periodosConDatos = meta.cobertura_contratos.filter(porPeriodo);
const disponibles = aniosDisponibles(periodosConDatos);
const ejercicio = view(Inputs.select([null, ...disponibles], {
  label: "Año",
  value: disponibles.find(a => String(a) === param("anio")) ?? null,
  format: (a) => a == null ? "Todos" : String(a)
}));
```

Los filtros se aplican al resumen, al gráfico de indicadores y a las tablas de órganos y expedientes. En 2023 se puede consultar el año entero o solo el semestre de cada periodo.

```js
direccion({anio:ejercicio, periodo, ambito});
const filtra = (d) => porPeriodo(d) && (ejercicio == null || Number(d.anio) === ejercicio);
const filtroOrganos = (d) => porAmbito(d) && d.periodo === (periodo ?? "todos") && Number(d.anio) === (ejercicio ?? 0);
const res = Array.from(resumen).filter(filtra);
const porIndicador = d3.rollups(res, (v) => d3.sum(v, (d) => Number(d.n)), (d) => d.indicador)
  .map(([indicador, n]) => ({indicador, n, etiqueta: etiqueta(indicador), descripcion: nombre(indicador), articulo: def.get(indicador)?.articulo}))
  .sort((a, b) => b.n - a.n);
const cs = Array.from(contratos).filter(filtra);
const cobertura = periodosConDatos.filter(filtra);
const nAnalizados = d3.sum(cobertura, (d) => d.n);
const desde = d3.min(cobertura, (d) => d.desde);
const hasta = d3.max(cobertura, (d) => d.hasta);
```

<div class="grid grid-cols-3">
  <div class="card">
    <h2>Expedientes analizados</h2>
    <span class="big">${nf.format(nAnalizados)}</span>
    <p class="muted">Fecha de referencia del ${fecha(desde)} al ${fecha(hasta)}</p>
  </div>
  <div class="card">
    <h2>Con alguna alerta</h2>
    <span class="big">${nf.format(cs.length)}</span>
    <p class="muted">${nAnalizados ? pct.format(cs.length / nAnalizados) : '—'} del total analizado</p>
  </div>
  <div class="card">
    <h2>Importe con alertas</h2>
    <span class="big">${meur(d3.sum(cs, (d) => d.importe))}</span>
    <p class="muted">Adjudicación sin IVA cuando consta</p>
  </div>
</div>

<div class="card">

## Alertas por indicador

Se cuenta una vez cada expediente por indicador. Un expediente puede tener varias alertas. La fecha es la de adjudicación o, si falta, la primera disponible entre formalización, publicación y actualización en PLACSP. El total incluye licitaciones en curso.

```js
display(Plot.plot({
  marginLeft: 290, marginRight: 60, width: 960,
  height: 40 + porIndicador.length * 34,
  x: {label: "Contratos con la alerta", grid: true, tickFormat: (d) => nf.format(d)},
  y: {label: null, domain: porIndicador.map((d) => d.etiqueta)},
  marks: [
    Plot.barX(porIndicador, {
      x: "n", y: "etiqueta", fill: "var(--theme-foreground-focus)", rx2: 4, insetTop: 4, insetBottom: 4,
      tip: true,
      title: (d) => `${d.descripcion}\n${nf.format(d.n)} contratos\nBase legal: ${d.articulo}`
    }),
    Plot.text(porIndicador, {x: "n", y: "etiqueta", text: (d) => nf.format(d.n), dx: 6, textAnchor: "start", fill: "currentColor"}),
    Plot.ruleX([0])
  ]
}));
```

</div>

<div class="card">

## Órganos de contratación

Se muestran los órganos con al menos diez expedientes en la selección. La tasa **Con alertas** incluye las señales informativas de peso cero.
**Oferta única**: parte de sus procedimientos abiertos y restringidos (con número de ofertas conocido) que recibieron una sola oferta.
**En menores**: parte del importe adjudicada mediante contratos menores, sin licitación. **Mayor adjudicatario** mide la cuota del primer proveedor entre los importes positivos atribuidos a un NIF.
La **cobertura** muestra qué parte del importe positivo se ha podido atribuir. Si hay varios adjudicatarios se exige un desglose por lotes que cuadre al céntimo. Una cobertura baja limita la comparación.

```js
const busquedaOrg = view(Inputs.search(Array.from(organos).filter(filtroOrganos), {format: (n) => `${n.toLocaleString("es-ES")} resultados`, placeholder: "Buscar órgano…"}));
```

```js
display(Inputs.table(busquedaOrg, {
  columns: ["organo_nombre", "n_contratos", "tasa_alertas", "tasa_oferta_unica", "cuota_menores", "cuota_mayor", "cobertura_importe", "importe", "periodo", "provincia"],
  header: {organo_nombre: "Órgano", provincia: "Provincia", periodo: "Periodo", n_contratos: "Contratos", tasa_alertas: "Con alertas", tasa_oferta_unica: "Oferta única", cuota_menores: "En menores", cuota_mayor: "Mayor adjudicatario", cobertura_importe: "Cobertura", importe: "Importe"},
  format: {tasa_alertas: (d) => d == null ? "—" : pct.format(d), tasa_oferta_unica: (d) => d == null ? "—" : pct.format(d), cuota_menores: (d) => d == null ? "—" : pct.format(d), cuota_mayor: (d) => d == null ? "—" : pct.format(d), cobertura_importe: (d) => d == null ? '—' : pct.format(d), hhi: (d) => d == null ? "—" : d.toFixed(2), importe: meur, n_contratos: (d) => nf.format(d), periodo: (d) => d === "todos" ? "Todos" : d === "estudio" ? "Estudio" : "Línea base"},
  sort: "tasa_alertas", reverse: true, rows: 15, select: false,
  width: {organo_nombre: 280, provincia: 80, periodo: 90, n_contratos: 80, tasa_alertas: 90, tasa_oferta_unica: 95, cuota_menores: 90, cuota_mayor: 140, cobertura_importe: 100, importe: 90}
}));
```

</div>

<div class="card">

## Contratos con alertas

Ordenados por puntuación e importe. La **puntuación** suma el peso de cada indicador que salta (de 0 a 1, según lo fiable que
resultó en las revisiones manuales): cuanto más alta, más señales y más sólidas. Los indicadores con peso 0 (empresa de menos de un año,
varias ofertas sin rebaja, fraccionamiento concentrado) se muestran como **informativos**: la reevaluación no encontró en ellos más
señal que en el indicador del que dependen, así que no suman a la puntuación ([metodología](./metodologia#pesos-de-los-indicadores)).

```js
const busquedaC = view(Inputs.search(cs, {format: (n) => `${n.toLocaleString("es-ES")} resultados`, placeholder: "Buscar por objeto, órgano o adjudicatario…"}));
```

```js
display(Inputs.table(busquedaC, {
  columns: ["fecha", "objeto", "importe", "puntuacion", "indicadores", "matiz", "organo_nombre", "adjudicatarios", "link"],
  header: {fecha: "Fecha", organo_nombre: "Órgano", objeto: "Objeto", adjudicatarios: "Adjudicatario(s)", importe: "Importe", procedimiento: "Procedimiento", indicadores: "Indicadores", matiz: "A tener en cuenta", puntuacion: "Puntuación", link: "Ficha"},
  format: {
    importe: meur,
    fecha: (d) => d == null ? "—" : new Date(d).toLocaleDateString("es-ES"),
    indicadores: (d) => d?.split(", ").map(etiqueta).join(" · "),
    matiz: (d) => (d ?? "").replace(/\b[a-z]+(?:_[a-z0-9]+)+\b/g, (c) => ETIQUETA_IND[c] ?? c),
    puntuacion: (d) => d.toLocaleString("es-ES", {minimumFractionDigits: 2, maximumFractionDigits: 2}),
    link: (d) => d ? htl.html`<a href=${d} target=_blank rel=noopener>PLACSP ↗</a>` : "—"
  },
  rows: 20, select: false, width: {fecha: 85, organo_nombre: 210, objeto: 260, adjudicatarios: 180, importe: 85, puntuacion: 90, indicadores: 230, matiz: 220, link: 85}
}));
```

</div>

<div class="card">

## Empresas vinculadas

A partir de aquí cada análisis usa su propia cobertura histórica. El selector superior se limita a las secciones anteriores.

Dos empresas están **vinculadas** si comparten administrador, consejero o socio fundador en el BORME (registros de la Comunitat, desde 2019).
Repartir contratos menores entre empresas de un mismo grupo puede servir para no superar el límite del contrato menor (15.000 € en servicios
y suministros, 40.000 € en obras; art. 118 LCSP), algo que el indicador de fraccionamiento por adjudicatario no detecta.
Aquí se listan los órganos que, en 12 meses, adjudicaron contratos menores del mismo tipo a empresas de un mismo grupo que **juntas**
superan el límite aunque **ninguna por separado** lo haga. Puede tener explicación (filiales especializadas, proveedores habituales de una zona):
es una señal para revisar. Por privacidad no se muestran las personas que vinculan a las empresas.

```js
const fv = Array.from(fracVinc, (d) => ({...d}));
const busquedaFV = view(Inputs.search(fv, {format: (n) => `${n.toLocaleString("es-ES")} resultados`, placeholder: "Buscar por órgano o empresa…", columns: ["organo_nombre", "empresas"]}));
```

```js
display(Inputs.table(busquedaFV, {
  columns: ["organo_nombre", "empresas", "max_acumulado_12m", "umbral", "contratos", "importe", "tipo_contrato", "desde", "hasta"],
  header: {organo_nombre: "Órgano", tipo_contrato: "Tipo", empresas: "Empresas del grupo", contratos: "Contratos menores", importe: "Importe total", max_acumulado_12m: "Suma máx. en 12 meses", umbral: "Límite legal", desde: "Desde", hasta: "Hasta"},
  format: {contratos: num, importe: (d) => eur.format(d), max_acumulado_12m: (d) => eur.format(d), umbral: (d) => eur.format(d),
    desde: (d) => d == null ? "—" : new Date(d).toLocaleDateString("es-ES"), hasta: (d) => d == null ? "—" : new Date(d).toLocaleDateString("es-ES")},
  width: {organo_nombre: 230, tipo_contrato: 90, empresas: 300, contratos: 130, importe: 100, max_acumulado_12m: 160, umbral: 100, desde: 85, hasta: 85},
  sort: "max_acumulado_12m", reverse: true, rows: 15, select: false
}));
```

</div>

<div class="card">

## Órganos que contratan con varias empresas de un mismo grupo

Órganos de contratación que han adjudicado contratos (de cualquier tipo, desde 2019) a **dos o más empresas vinculadas** entre sí por
administradores, consejeros o socios fundadores comunes en el BORME. Muchas veces es normal: las filiales de un grupo se especializan
(obra civil, agua, transporte) o forman UTE. Interesa sobre todo cuando las empresas del grupo **compiten entre sí** en las mismas licitaciones
o se reparten contratos de un mismo servicio, porque la competencia sería solo aparente. PLACSP no publica la lista de licitadores,
así que esa comprobación hay que hacerla en el expediente de cada contrato.

```js
const ro = Array.from(redesOrg, (d) => ({...d, fuente: d.fuente === "regcon" ? "Registro GVA" : "PLACSP"}));
const busquedaRO = view(Inputs.search(ro, {format: (n) => `${n.toLocaleString("es-ES")} resultados`, placeholder: "Buscar por órgano o empresa…", columns: ["organo_nombre", "empresas"]}));
```

```js
display(Inputs.table(busquedaRO, {
  columns: ["organo_nombre", "empresas", "importe", "contratos", "empresas_del_grupo", "desde", "hasta", "fuente"],
  header: {organo_nombre: "Órgano", empresas_del_grupo: "Nº de empresas", empresas: "Empresas", contratos: "Contratos", importe: "Importe", desde: "Desde", hasta: "Hasta", fuente: "Fuente"},
  format: {contratos: num, empresas_del_grupo: num, importe: meur, desde: (d) => d == null ? "—" : new Date(d).toLocaleDateString("es-ES"), hasta: (d) => d == null ? "—" : new Date(d).toLocaleDateString("es-ES")},
  width: {organo_nombre: 260, empresas_del_grupo: 120, empresas: 320, contratos: 85, importe: 90, desde: 85, hasta: 85, fuente: 100},
  sort: "importe", reverse: true, rows: 15, select: false
}));
```

<p class="muted">Solo se muestran empresas: por privacidad no se publican las personas que las vinculan. Los vínculos se deducen por coincidencia de nombre en el BORME (registros de la Comunitat desde 2019) y pueden incluir homónimos.</p>

</div>

<div class="card">

## Lotes de una misma licitación ganados por empresas vinculadas

Licitaciones en las que **dos o más empresas del mismo grupo** (administradores, consejeros o socios fundadores comunes) ganan lotes distintos
o son adjudicatarias a la vez. Puede ser legítimo: cada empresa del grupo se presenta a un lote distinto, o es un acuerdo marco con varios adjudicatarios.
Se resaltan las licitaciones en las que **ningún lote recibió más ofertas que empresas del grupo adjudicatarias**: la competencia pudo ser solo aparente
(las ofertas de empresas de un mismo grupo tienen reglas propias, LCSP art. 149.3 y RGLCAP art. 86, y los indicios de colusión deben comunicarse a la CNMC, art. 132.3). No se cuentan aquí los contratos menores, que en PLACSP declaran casi siempre una sola oferta.

```js
const lv = Array.from(lotesVinc, (d) => ({...d, fuente: d.fuente === "regcon" ? "Registro GVA" : "PLACSP", aviso: d.solo_ofertas_del_grupo ? "Solo ofertas del grupo" : ""}));
const soloGrupo = view(Inputs.toggle({label: "Solo las que no tuvieron más ofertas que empresas del grupo", value: false}));
```

```js
const lvF = soloGrupo ? lv.filter((d) => d.solo_ofertas_del_grupo) : lv;
display(html`<p class="muted">${lvF.length.toLocaleString("es-ES")} licitaciones · ${meur(d3.sum(lvF, (d) => d.importe))} adjudicados a las empresas del grupo.</p>`);
display(Inputs.table(lvF, {
  columns: ["aviso", "fecha", "organo_nombre", "objeto", "empresas", "importe", "lotes_del_grupo", "n_lotes", "ofertas_max", "procedimiento", "link"],
  header: {aviso: "Aviso", fecha: "Fecha", organo_nombre: "Órgano", objeto: "Objeto", empresas: "Empresas del grupo", importe: "Importe del grupo", lotes_del_grupo: "Lotes del grupo", n_lotes: "Lotes", ofertas_max: "Máx. ofertas por lote", procedimiento: "Procedimiento", link: "Ficha"},
  format: {fecha: (d) => d == null ? "—" : new Date(d).toLocaleDateString("es-ES"), importe: meur, lotes_del_grupo: num, n_lotes: (d) => d == null ? "—" : num(d), ofertas_max: (d) => d == null ? "—" : num(d),
    link: (d) => d ? htl.html`<a href=${d} target=_blank rel=noopener>Ficha ↗</a>` : "—"},
  width: {aviso: 150, fecha: 85, organo_nombre: 220, objeto: 260, empresas: 300, importe: 100, lotes_del_grupo: 90, n_lotes: 60, ofertas_max: 110, procedimiento: 150, link: 70},
  rows: 12, select: false
}));
```

</div>

<div class="card">

## Ayudas de una misma convocatoria a empresas vinculadas

Convocatorias de la Base de Datos Nacional de Subvenciones en las que **dos o más empresas vinculadas** entre sí reciben ayudas.
Muchas bases limitan la ayuda por beneficiario, y las normas de ayudas de Estado (*minimis*, definición de pyme) cuentan como una sola empresa a las que tienen
el mismo control. Presentarse con varias sociedades del grupo puede servir para superar esos límites. «Cuota» es la parte del total de la convocatoria
que se lleva el grupo. Tener varias sociedades premiadas no es irregular por sí mismo: hay que leer las bases de cada convocatoria.

```js
const sv = Array.from(subvVinc, (d) => ({...d, tipo: d.financiero ? "Préstamo o garantía" : d.concesion_directa ? "Concesión directa" : "Concurrencia"}));
const busquedaSV = view(Inputs.search(sv, {format: (n) => `${n.toLocaleString("es-ES")} convocatorias y grupos`, placeholder: "Buscar por convocatoria, concedente o empresa…", columns: ["convocatoria", "concedente", "empresas"]}));
```

```js
display(Inputs.table(busquedaSV, {
  columns: ["convocatoria", "concedente", "empresas", "importe", "cuota", "empresas_del_grupo", "beneficiarios_convocatoria", "tipo", "desde", "hasta"],
  header: {convocatoria: "Convocatoria", concedente: "Concedente", empresas: "Empresas del grupo", importe: "Ayuda al grupo", cuota: "Cuota", empresas_del_grupo: "Nº de empresas", beneficiarios_convocatoria: "Beneficiarios de la convocatoria", tipo: "Tipo", desde: "Desde", hasta: "Hasta"},
  format: {importe: meur, cuota: (d) => d == null ? "—" : pct.format(d), empresas_del_grupo: num, beneficiarios_convocatoria: num,
    desde: (d) => d == null ? "—" : new Date(d).toLocaleDateString("es-ES"), hasta: (d) => d == null ? "—" : new Date(d).toLocaleDateString("es-ES")},
  width: {convocatoria: 320, concedente: 200, empresas: 300, importe: 100, cuota: 70, empresas_del_grupo: 90, beneficiarios_convocatoria: 120, tipo: 130, desde: 85, hasta: 85},
  sort: "importe", reverse: true, rows: 12, select: false
}));
```

<p class="muted">Los grupos de beneficiarios se calculan con el mismo método que los de adjudicatarios, pero sobre las empresas que reciben ayudas. Solo se muestran empresas: nunca las personas que las vinculan.</p>

</div>

<div class="card">

## Anomalías estadísticas

**Contratos atípicos.** Un modelo estadístico de detección de anomalías (*isolation forest* o bosque de aislamiento) compara cada licitación con las de su mismo tipo
(obras, servicios, suministros) según el importe, la rebaja sobre el presupuesto, el número de ofertas, el plazo de presentación,
las modificaciones, los lotes y el procedimiento. Se listan el 1 % más atípico de cada tipo que además tiene algún rasgo extremo
en la dirección de riesgo. Que un contrato sea atípico no significa que sea irregular: grandes infraestructuras o suministros
centralizados son atípicos por naturaleza.

```js
const an = Array.from(anomalias, (d) => ({...d}));
const busquedaAn = view(Inputs.search(an, {format: (n) => `${n.toLocaleString("es-ES")} contratos`, placeholder: "Buscar por órgano u objeto…", columns: ["organo_nombre", "objeto", "motivos"]}));
```

```js
display(Inputs.table(busquedaAn, {
  columns: ["fecha", "objeto", "importe", "motivos", "organo_nombre", "tipo_contrato", "rebaja", "ofertas", "modificaciones", "link"],
  header: {fecha: "Fecha", tipo_contrato: "Tipo", organo_nombre: "Órgano", objeto: "Objeto", importe: "Importe", rebaja: "Rebaja", ofertas: "Ofertas", modificaciones: "Modificaciones", motivos: "Rasgos de riesgo", link: "Ficha"},
  format: {fecha: (d) => d == null ? "—" : new Date(d).toLocaleDateString("es-ES"), importe: meur, rebaja: (d) => d == null ? "—" : pct.format(d), ofertas: (d) => d == null ? "—" : num(d), modificaciones: (d) => d == null ? "—" : num(d),
    link: (d) => d ? htl.html`<a href=${d} target=_blank rel=noopener>PLACSP ↗</a>` : "—"},
  width: {fecha: 85, tipo_contrato: 90, organo_nombre: 200, objeto: 260, importe: 90, rebaja: 70, ofertas: 70, modificaciones: 120, motivos: 260, link: 85},
  rows: 12, select: false
}));
```

**Ley de Benford.** En muchos conjuntos de importes reales, las dos primeras cifras siguen una distribución conocida (ley de Benford).
Para los órganos con al menos 300 licitaciones se mide cuánto se apartan de ella (desviación media, MAD: cuanto más alta, más se aleja)
y si esa desviación sería muy improbable por azar (p < 0,001, calculado por simulación; p es la probabilidad de ver esa desviación por pura casualidad).
En la última columna, «19 (+3,4 puntos)» significa que los importes que empiezan por 19 aparecen 3,4 puntos porcentuales más de lo que predice la ley. Es una señal **débil**: tarifas, precios unitarios o importes redondos también la rompen. Sirve para
elegir qué mirar, no para concluir nada.

```js
display(Inputs.table(Array.from(benford, (d) => ({...d})), {
  columns: ["organo_nombre", "contratos", "mad", "p_valor", "desviacion_significativa", "cifras_sobrerrepresentadas"],
  header: {organo_nombre: "Órgano", contratos: "Licitaciones", mad: "Desviación (MAD)", p_valor: "p", desviacion_significativa: "Significativa", cifras_sobrerrepresentadas: "Cifras iniciales que aparecen de más"},
  format: {contratos: num, mad: (d) => d.toFixed(4).replace(".", ","), p_valor: (d) => d < 0.001 ? "< 0,001" : d.toFixed(3).replace(".", ","), desviacion_significativa: (d) => d ? "Sí" : "No",
    cifras_sobrerrepresentadas: (d) => (d ?? "").replace(/(\d)\.(\d)/g, "$1,$2").replace(/ pp\)/g, " puntos)")},
  width: {organo_nombre: 280, contratos: 90, mad: 130, p_valor: 70, desviacion_significativa: 100, cifras_sobrerrepresentadas: 360},
  sort: "mad", reverse: true, rows: 10, select: false
}));
```

</div>
