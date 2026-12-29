import { Buffer } from "node:buffer";
import { readFileSync } from "node:fs";

const marca = `<svg xmlns="http://www.w3.org/2000/svg" width="37" height="37" viewBox="0 0 40 40" fill="none" aria-hidden="true">
  <circle cx="20" cy="20" r="20" fill="#103f38"/>
  <path d="M10 28V18h5v10zm8 0V12h5v16zm8 0V8h5v20z" fill="#faf7ec"/>
  <circle cx="12.5" cy="12.5" r="2.8" fill="#ff865b"/>
</svg>`;

export default {
  title: "Observatorio del gasto público · Comunitat Valenciana",
  lang: "es",
  root: "src",
  style: "observatorio.css",
  home: "Observatorio del gasto público",
  pages: [
    {
      name: "Explorar",
      collapsible: false,
      pages: [
        { name: "Buscador de datos", path: "/explorar" },
        { name: "Mapa municipal", path: "/mapa" },
        { name: "Ficha por entidad", path: "/entidad" },
        { name: "Coste de los servicios", path: "/servicios" },
        { name: "Estado y novedades", path: "/estado" },
      ],
    },
    {
      name: "Cuentas públicas",
      collapsible: false,
      pages: [
        { name: "Presupuestos y gastos", path: "/presupuestos" },
        { name: "Cuentas municipales y entes", path: "/cuentas" },
        { name: "Servicios sociales", path: "/sociales" },
        { name: "Contratos", path: "/contratos" },
        { name: "Subvenciones", path: "/subvenciones" },
        { name: "Pagos y caja fija", path: "/tesoreria" },
        { name: "Inversión local y reconstrucción", path: "/inversiones" },
        { name: "Registros locales y encargos", path: "/local" },
        { name: "Fondos y trazabilidad", path: "/fondos" },
        { name: "Fondos europeos", path: "/europa" },
      ],
    },
    {
      name: "Investigaciones",
      collapsible: false,
      pages: [
        { name: "Dossiers por sector", path: "/investigaciones" },
        { name: "Financiación de los partidos", path: "/partidos" },
        { name: "Financiación de medios", path: "/medios" },
        { name: "Cargos y contexto político", path: "/cargos" },
        { name: "Antes y después de julio de 2023", path: "/comparacion" },
        { name: "Indicadores de riesgo", path: "/indicadores" },
        { name: "Señales y contraste estadístico", path: "/contraste" },
      ],
    },
    {
      name: "Documentación",
      collapsible: false,
      pages: [
        { name: "Normativa", path: "/normativa" },
        { name: "Metodología y fuentes", path: "/metodologia" },
      ],
    },
  ],
  header: `<div class="cabecera">
    <a class="marca" href="./">${marca}<span>Observatorio del gasto público<small>Comunitat Valenciana</small></span></a>
    <nav aria-label="Navegación principal"><a href="./mapa">Mapa</a><a href="./explorar">Buscador</a><a href="./investigaciones">Investigaciones</a><a href="./estado">Datos</a></nav>
    <button id="abrir-menu" aria-label="Menú de secciones" aria-controls="observablehq-sidebar" aria-expanded="false">
      <svg viewBox="0 0 24 24" width="21" height="21" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M2 5h20M2 12h20M2 19h20"/></svg>Menú</button>
    </div>`,
  footer: `<div class="pie"><div>Observatorio del gasto público <span>· Comunitat Valenciana</span></div>
    <a href="./estado">Datos abiertos</a><a href="./metodologia">Metodología</a>
    <a href="https://github.com/bbotella/observatorio-gasto-valenciano">Código en GitHub ↗</a></div>
    <p>Las señales sirven para revisar expedientes. Por sí solas no acreditan una irregularidad.</p>`,
  search: true,
  pager: false,
  toc: { label: "En esta página" },
  head: `<link rel="icon" type="image/svg+xml" href="data:image/svg+xml;base64,${Buffer.from(marca).toString("base64")}">
    <script>${readFileSync(new URL("./navegacion.js", import.meta.url), "utf8")}</script>`,
};
