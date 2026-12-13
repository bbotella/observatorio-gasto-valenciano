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
const meta = FileAttachment("data/meta.json").json();
const defs = FileAttachment("data/indicadores.parquet").parquet();
const resumen = FileAttachment("data/alertas_resumen.parquet").parquet();
const organos = FileAttachment("data/organos.parquet").parquet();
const contratos = FileAttachment("data/contratos_alertas.parquet").parquet();
const fracVinc = FileAttachment("data/fraccionamiento_vinculadas.parquet").parquet();
const redesOrg = FileAttachment("data/redes_organos.parquet").parquet();
const benford = FileAttachment("data/benford.parquet").parquet();
const anomalias = FileAttachment("data/anomalias_contratos.parquet").parquet();
```

```js
const nf = new Intl.NumberFormat("es-ES");
const eur = new Intl.NumberFormat("es-ES", {style: "currency", currency: "EUR", maximumFractionDigits: 0});
const pct = new Intl.NumberFormat("es-ES", {style: "percent", maximumFractionDigits: 0});
const def = new Map(Array.from(defs, (d) => [d.indicador, d]));
const nombre = (cod) => def.get(cod)?.descripcion ?? cod;
const ETIQUETA = {
  oferta_unica: "Una sola oferta", menor_cerca_umbral: "Menor justo bajo el umbral", menor_cerca_umbral_acompanado: "Menor bajo el umbral, acompañado", menor_cerca_umbral_reparto: "Menor bajo el umbral, reparto entre empresas", criterios_subjetivos: "Criterios de juicio de valor mayoritarios", criterios_subjetivos_depurado: "Juicio de valor mayoritario (depurado)",
  fraccionamiento: "Posible fraccionamiento", negociado_sin_publicidad: "Negociado sin publicidad",
  plazo_corto: "Plazo de ofertas corto", emergencia: "Emergencia",
  adjudicacion_sobre_presupuesto: "Adjudicado sobre el presupuesto", oferta_sin_baja: "Varias ofertas, sin rebaja",
  menor_supera_umbral: "Menor por encima del umbral", modificacion_excesiva: "Modificados > 50 %",
  prorroga_excesiva: "Prórrogas más allá de 5 años",
  directa_no_nominativa: "Subvención directa no nominativa",
  beneficiario_recurrente_directa: "Beneficiario recurrente (directas)",
  publicacion_tardia: "Comunicación tardía a BDNS",
  beneficiario_tambien_contratista: "Beneficiario también contratista",
  beneficiario_contratista_otro_organismo: "Beneficiario contratista de otro organismo (≥ 500.000 €)",
  oferta_unica_sda: "Una sola oferta en un sistema dinámico",
  oferta_sin_baja_ofertas_encima: "Sin rebaja y las demás ofertas por encima",
  oferta_sin_baja_unica_admitida: "Única oferta admitida, al presupuesto",
  emergencia_impropia: "Emergencia para un servicio ordinario",
  emergencia_dana_tardia: "Emergencia DANA tardía (> 6 meses)",
  plazo_corto_un_dia: "Plazo de ofertas un día corto",
  menor_igual_umbral: "Menor justo en el umbral",
  fraccionamiento_concentrado: "Fraccionamiento concentrado",
  empresa_reciente: "Empresa de menos de un año",
  empresa_reciente_sin_concurrencia: "Empresa nueva sin concurrencia (≥ 15.000 €)",
  empresa_reciente_subvencion: "Empresa beneficiaria de menos de un año",
  entidad_reciente_subvencion: "Entidad beneficiaria recién inscrita",
  linea_directa_recurrente: "Línea de concesión directa repetida",
  fraccionamiento_vinculadas: "Fraccionamiento entre empresas vinculadas"
};
const etiqueta = (cod) => ETIQUETA[cod] ?? nombre(cod);
const meur = (d) => d == null ? "—" : d >= 1e6 ? `${(d / 1e6).toLocaleString("es-ES", {maximumFractionDigits: 1})} M€` : `${Math.round(d / 1e3).toLocaleString("es-ES")} k€`;
const PERIODOS = new Map([["Todos", null], ["Estudio (desde jul. 2023)", "estudio"], ["Línea base (2019 – jun. 2023)", "linea_base"]]);
const AMBITOS = new Map([["Todos", null], ["Generalitat y sector público autonómico", "autonomica"], ["Entidades locales", "local"], ["Órganos estatales con sede en la CV", "estatal_en_cv"]]);
```

```js
const periodo = view(Inputs.select(PERIODOS, {label: "Periodo"}));
const ambito = view(Inputs.select(AMBITOS, {label: "Administración"}));
```

```js
const filtra = (d) => (!periodo || d.periodo === periodo) && (!ambito || d.ambito === ambito);
const res = Array.from(resumen).filter(filtra);
const porIndicador = d3.rollups(res, (v) => d3.sum(v, (d) => Number(d.n)), (d) => d.indicador)
  .map(([indicador, n]) => ({indicador, n, etiqueta: etiqueta(indicador), descripcion: nombre(indicador), articulo: def.get(indicador)?.articulo}))
  .sort((a, b) => b.n - a.n);
const cs = Array.from(contratos).filter(filtra);
const fuente = meta.fuentes.contratos;
```

<div class="grid grid-cols-3">
  <div class="card">
    <h2>Contratos analizados</h2>
    <span class="big">${nf.format(fuente?.[0] ?? 0)}</span>
    <p class="muted">De ${fuente?.[1] ?? "—"} a ${fuente?.[2] ?? "—"}</p>
  </div>
  <div class="card">
    <h2>Contratos con alguna alerta</h2>
    <span class="big">${nf.format(cs.length)}</span>
    <p class="muted">Con los filtros seleccionados</p>
  </div>
  <div class="card">
    <h2>Importe de esos contratos</h2>
    <span class="big">${eur.format(d3.sum(cs, (d) => d.importe))}</span>
    <p class="muted">Adjudicación sin IVA</p>
  </div>
</div>

<div class="card">

## Alertas por indicador

```js
display(Plot.plot({
  marginLeft: 210, marginRight: 50,
  height: 40 + porIndicador.length * 34,
  x: {label: "Contratos con la alerta", grid: true},
  y: {label: null, domain: porIndicador.map((d) => d.etiqueta)},
  marks: [
    Plot.barX(porIndicador, {
      x: "n", y: "etiqueta", fill: "var(--theme-foreground-focus)", rx2: 4, insetTop: 4, insetBottom: 4,
      tip: true,
      title: (d) => `${d.descripcion}\n${nf.format(d.n)} contratos\nBase: Ley 9/2017, ${d.articulo}`
    }),
    Plot.text(porIndicador, {x: "n", y: "etiqueta", text: (d) => nf.format(d.n), dx: 6, textAnchor: "start", fill: "currentColor"}),
    Plot.ruleX([0])
  ]
}));
```

</div>

<div class="card">

## Órganos de contratación

Solo órganos con al menos 10 contratos en el periodo. La **tasa de oferta única** se calcula
sobre procedimientos abiertos y restringidos con nº de ofertas conocido; la **cuota del mayor
adjudicatario** mide qué parte del importe se lleva el principal proveedor y la columna **en menores** la parte adjudicada mediante contratos menores, sin licitación. Ambas reflejan la concentración del importe.

```js
const busquedaOrg = view(Inputs.search(Array.from(organos).filter(filtra), {format: (n) => `${n.toLocaleString("es-ES")} resultados`, placeholder: "Buscar órgano…"}));
```

```js
display(Inputs.table(busquedaOrg, {
  columns: ["organo_nombre", "provincia", "periodo", "n_contratos", "tasa_alertas", "tasa_oferta_unica", "cuota_menores", "cuota_mayor", "importe"],
  header: {organo_nombre: "Órgano", provincia: "Provincia", periodo: "Periodo", n_contratos: "Contratos", tasa_alertas: "Con alertas", tasa_oferta_unica: "Oferta única", cuota_menores: "En menores", cuota_mayor: "Mayor adjud.", importe: "Importe"},
  format: {tasa_alertas: (d) => d == null ? "—" : pct.format(d), tasa_oferta_unica: (d) => d == null ? "—" : pct.format(d), cuota_menores: (d) => d == null ? "—" : pct.format(d), cuota_mayor: (d) => d == null ? "—" : pct.format(d), hhi: (d) => d == null ? "—" : d.toFixed(2), importe: meur, n_contratos: (d) => nf.format(d), periodo: (d) => d === "estudio" ? "Estudio" : "Línea base"},
  sort: "tasa_alertas", reverse: true, rows: 15,
  width: {organo_nombre: 250, provincia: 75, periodo: 80, n_contratos: 70, tasa_alertas: 80, tasa_oferta_unica: 85, cuota_menores: 80, cuota_mayor: 90, importe: 75}
}));
```

</div>

<div class="card">

## Contratos con alertas

Ordenados por puntuación (suma de pesos de sus indicadores) e importe. Los indicadores con peso 0 (empresa de menos de un año,
varias ofertas sin rebaja, fraccionamiento concentrado) se muestran como **informativos**: la reevaluación no encontró en ellos más
señal que en el indicador del que dependen, así que no suman a la puntuación ([metodología](./metodologia#pesos-de-los-indicadores)).

```js
const busquedaC = view(Inputs.search(cs, {format: (n) => `${n.toLocaleString("es-ES")} resultados`, placeholder: "Buscar por objeto, órgano o adjudicatario…"}));
```

```js
display(Inputs.table(busquedaC, {
  columns: ["fecha", "organo_nombre", "objeto", "adjudicatarios", "importe", "indicadores", "matiz", "link"],
  header: {fecha: "Fecha", organo_nombre: "Órgano", objeto: "Objeto", adjudicatarios: "Adjudicatario(s)", importe: "Importe", procedimiento: "Procedimiento", indicadores: "Indicadores", matiz: "A tener en cuenta", puntuacion: "Puntuación", link: "Ficha"},
  format: {
    importe: meur,
    fecha: (d) => d == null ? "—" : new Date(d).toLocaleDateString("es-ES"),
    indicadores: (d) => d?.split(", ").map(etiqueta).join(" · "),
    matiz: (d) => d ?? "",
    puntuacion: (d) => d.toLocaleString("es-ES", {minimumFractionDigits: 2, maximumFractionDigits: 2}),
    link: (d) => d ? htl.html`<a href=${d} target=_blank rel=noopener>PLACSP ↗</a>` : "—"
  },
  rows: 20, width: {fecha: 85, organo_nombre: 210, objeto: 300, adjudicatarios: 180, importe: 75, indicadores: 210, matiz: 220, link: 75}
}));
```

</div>

<div class="card">

## Empresas vinculadas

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
  columns: ["organo_nombre", "tipo_contrato", "empresas", "contratos", "importe", "max_acumulado_12m", "umbral", "desde", "hasta"],
  header: {organo_nombre: "Órgano", tipo_contrato: "Tipo", empresas: "Empresas del grupo", contratos: "Contratos menores", importe: "Importe", max_acumulado_12m: "Máximo en 12 meses", umbral: "Límite", desde: "Desde", hasta: "Hasta"},
  format: {importe: (d) => eur.format(d), max_acumulado_12m: (d) => eur.format(d), umbral: (d) => eur.format(d),
    desde: (d) => d == null ? "—" : new Date(d).toLocaleDateString("es-ES"), hasta: (d) => d == null ? "—" : new Date(d).toLocaleDateString("es-ES")},
  width: {organo_nombre: 230, tipo_contrato: 80, empresas: 320, contratos: 80, importe: 85, max_acumulado_12m: 95, umbral: 70, desde: 85, hasta: 85},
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
  columns: ["organo_nombre", "empresas_del_grupo", "empresas", "contratos", "importe", "desde", "hasta", "fuente"],
  header: {organo_nombre: "Órgano", empresas_del_grupo: "Empresas del grupo", empresas: "Empresas", contratos: "Contratos", importe: "Importe", desde: "Desde", hasta: "Hasta", fuente: "Fuente"},
  format: {importe: (d) => eur.format(d ?? 0), desde: (d) => d == null ? "—" : new Date(d).toLocaleDateString("es-ES"), hasta: (d) => d == null ? "—" : new Date(d).toLocaleDateString("es-ES")},
  width: {organo_nombre: 260, empresas_del_grupo: 80, empresas: 340, contratos: 75, importe: 100, desde: 85, hasta: 85, fuente: 90},
  sort: "importe", reverse: true, rows: 15, select: false
}));
```

<p class="muted">Solo se muestran empresas: por privacidad no se publican las personas que las vinculan. Los vínculos se deducen por coincidencia de nombre en el BORME (registros de la Comunitat desde 2019) y pueden incluir homónimos.</p>

</div>

<div class="card">

## Anomalías estadísticas

**Contratos atípicos.** Un modelo de detección de anomalías (bosque de aislamiento) compara cada licitación con las de su mismo tipo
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
  columns: ["fecha", "tipo_contrato", "organo_nombre", "objeto", "importe", "rebaja", "ofertas", "modificaciones", "motivos", "link"],
  header: {fecha: "Fecha", tipo_contrato: "Tipo", organo_nombre: "Órgano", objeto: "Objeto", importe: "Importe", rebaja: "Rebaja", ofertas: "Ofertas", modificaciones: "Modif.", motivos: "Rasgos de riesgo", link: "Ficha"},
  format: {fecha: (d) => d == null ? "—" : new Date(d).toLocaleDateString("es-ES"), importe: (d) => eur.format(d), rebaja: (d) => d == null ? "—" : pct.format(d), ofertas: (d) => d ?? "—",
    link: (d) => d ? htl.html`<a href=${d} target=_blank rel=noopener>PLACSP ↗</a>` : "—"},
  width: {fecha: 85, tipo_contrato: 80, organo_nombre: 200, objeto: 280, importe: 100, rebaja: 60, ofertas: 60, modificaciones: 60, motivos: 260, link: 75},
  rows: 12, select: false
}));
```

**Ley de Benford.** En muchos conjuntos de importes reales, las dos primeras cifras siguen una distribución conocida (ley de Benford).
Para los órganos con al menos 300 licitaciones se mide cuánto se apartan de ella y si esa desviación sería muy improbable por azar
(p < 0,001, por simulación). Es una señal **débil**: tarifas, precios unitarios o importes redondos también la rompen. Sirve para
elegir qué mirar, no para concluir nada.

```js
display(Inputs.table(Array.from(benford, (d) => ({...d})), {
  columns: ["organo_nombre", "contratos", "mad", "p_valor", "desviacion_significativa", "cifras_sobrerrepresentadas"],
  header: {organo_nombre: "Órgano", contratos: "Licitaciones", mad: "Desviación (MAD)", p_valor: "p", desviacion_significativa: "Significativa", cifras_sobrerrepresentadas: "Cifras iniciales sobrerrepresentadas"},
  format: {mad: (d) => d.toFixed(4).replace(".", ","), p_valor: (d) => d < 0.001 ? "< 0,001" : d.toFixed(3).replace(".", ","), desviacion_significativa: (d) => d ? "Sí" : "No"},
  width: {organo_nombre: 300, contratos: 80, mad: 90, p_valor: 60, desviacion_significativa: 80, cifras_sobrerrepresentadas: 280},
  sort: "mad", reverse: true, rows: 10, select: false
}));
```

</div>
