export default {
  title: "Observatorio del gasto público · Comunitat Valenciana",
  lang: "es",
  root: "src",
  pages: [
    {name: "Ficha por entidad", path: "/entidad"},
    {name: "Presupuestos y gastos", path: "/presupuestos"},
    {name: "Contratos", path: "/contratos"},
    {name: "Subvenciones", path: "/subvenciones"},
    {name: "Cargos y contexto político", path: "/cargos"},
    {name: "Financiación de los partidos", path: "/partidos"},
    {name: "Financiación de medios", path: "/medios"},
    {name: "Normativa", path: "/normativa"},
    {name: "Indicadores de riesgo", path: "/indicadores"},
    {name: "Antes y después de julio de 2023", path: "/comparacion"},
    {name: "Metodología y fuentes", path: "/metodologia"}
  ],
  footer: "Datos abiertos de fuentes públicas (Hacienda, PLACSP, BDNS, BOE, GVA). Los indicadores de riesgo señalan patrones a revisar; no constituyen prueba de irregularidad.",
  search: true,
  toc: {label: "En esta página"},
  // El buscador de Observable trae el texto «Search» fijo: lo traducimos al cargar la página.
  head: `<script>addEventListener("DOMContentLoaded", () => { const i = document.querySelector("#observablehq-search input"); if (i) i.placeholder = "Buscar"; });</script>`
};
