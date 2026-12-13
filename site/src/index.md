---
title: Inicio
toc: false
---

# Observatorio del gasto público de la Comunitat Valenciana

Presupuestos, contratos y subvenciones de la Generalitat Valenciana, las diputaciones de Alicante, Castellón y Valencia y los
542 ayuntamientos de la Comunitat, con la legislación que los regula y una batería de **indicadores de riesgo** inspirados en
la literatura internacional (OCDE, Comisión Europea, Government Transparency Institute).

El periodo de estudio arranca en **julio de 2023**, con el Consell surgido de las elecciones de mayo de 2023; los años 2019 a junio de 2023
sirven de línea base de comparación.

<div class="warning" label="Importante">
Los indicadores señalan patrones que merecen revisión; <strong>no</strong> constituyen prueba ni acusación de irregularidad.
Cada dato enlaza al registro oficial del que procede.
</div>

```js
import {meur, num, fecha, MESES} from "./components/fmt.js";
const r = await FileAttachment("data/resumen.json").json();
```

<div class="grid grid-cols-4">
  <div class="card">
    <h2>Presupuesto inicial de la Generalitat ${r.presupuesto_gva?.anio ?? ""}</h2>
    <span class="big">${meur(r.presupuesto_gva?.inicial)}</span>
    <p class="muted">Administración de la Generalitat</p>
  </div>
  <div class="card">
    <h2>Contratos de la Generalitat</h2>
    <span class="big">${num(r.regcon?.n)}</span>
    <p class="muted">${meur(r.regcon?.importe)} adjudicados desde ${fecha(r.regcon?.desde)}</p>
  </div>
  <div class="card">
    <h2>Subvenciones concedidas</h2>
    <span class="big">${meur(r.bdns?.importe)}</span>
    <p class="muted">${num(r.bdns?.n)} concesiones en la Base de Datos Nacional de Subvenciones desde ${fecha(r.bdns?.desde)}</p>
  </div>
  <div class="card">
    <h2>Contratos con alguna alerta</h2>
    <span class="big">${num(r.contratos_con_alertas)}</span>
    <p class="muted">Señales a revisar, no irregularidades</p>
  </div>
</div>

<div class="grid grid-cols-3">
  <a class="card" href="./entidad" style="text-decoration:none;color:inherit">
    <h2>Ficha por entidad</h2>
    <p>Todo sobre un ayuntamiento o una diputación en una sola página: quién gobierna, cómo gasta, qué contrata y con quién, y qué alertas tiene.</p>
  </a>
  <a class="card" href="./presupuestos" style="text-decoration:none;color:inherit">
    <h2>Presupuestos y gastos</h2>
    <p>Presupuesto inicial frente a gasto ejecutado de la Generalitat (2019–${r.presupuesto_gva?.anio ?? ""}) y explorador de cada ayuntamiento: capítulos, gasto por habitante frente a municipios de su tamaño, alertas y control interno de la Sindicatura.</p>
  </a>
  <a class="card" href="./contratos" style="text-decoration:none;color:inherit">
    <h2>Contratos</h2>
    <p>Contratos por año y procedimiento, principales adjudicatarios, contratos de más de un millón y anuncios europeos (TED) con oferta única.</p>
  </a>
  <a class="card" href="./subvenciones" style="text-decoration:none;color:inherit">
    <h2>Subvenciones</h2>
    <p>Concurrencia competitiva frente a concesión directa, quién concede y quién recibe, programas masivos, ayudas de la DANA y lo realmente pagado.</p>
  </a>
  <a class="card" href="./cargos" style="text-decoration:none;color:inherit">
    <h2>Cargos y contexto político</h2>
    <p>Quién gobierna la Generalitat, las diputaciones y cada ayuntamiento, y las reuniones registradas con grupos de interés.</p>
  </a>
  <a class="card" href="./partidos" style="text-decoration:none;color:inherit">
    <h2>Financiación de los partidos</h2>
    <p>Subvenciones electorales y de funcionamiento, dotaciones a los grupos, deuda bancaria y pistas de posible financiación irregular.</p>
  </a>
  <a class="card" href="./normativa" style="text-decoration:none;color:inherit">
    <h2>Normativa</h2>
    <p>${num(r.articulos?.normas)} normas estatales y autonómicas, con buscador en ${num(r.articulos?.n)} artículos.</p>
  </a>
  <a class="card" href="./indicadores" style="text-decoration:none;color:inherit">
    <h2>Indicadores de riesgo</h2>
    <p>Alertas por contrato y por órgano: oferta única, fraccionamiento, negociados sin publicidad, emergencias…</p>
  </a>
  <a class="card" href="./comparacion" style="text-decoration:none;color:inherit">
    <h2>Antes y después de julio de 2023</h2>
    <p>Qué ha cambiado en la forma de contratar de cada órgano, con pruebas estadísticas.</p>
  </a>
  <a class="card" href="./metodologia" style="text-decoration:none;color:inherit">
    <h2>Metodología y fuentes</h2>
    <p>Cómo se calcula cada indicador, de dónde salen los datos y qué limitaciones tienen.</p>
  </a>
</div>

<div class="note" label="Cobertura de los datos">
<ul>
<li>Presupuestos y liquidaciones municipales (Hacienda): ${r.eell?.desde}–${r.eell?.hasta}; última liquidación, ${r.eell?.ultima_liquidacion}.</li>
<li>Presupuesto de la Generalitat (Sindicatura de Comptes y ejecución mensual en datos abiertos de la Generalitat): 2019–${r.presupuesto_gva?.anio}; el último año, hasta ${MESES[r.presupuesto_gva?.mes] ?? `el mes ${r.presupuesto_gva?.mes}`}.</li>
<li>Registro Oficial de Contratos de la Generalitat: ${fecha(r.regcon?.desde)} – ${fecha(r.regcon?.hasta)}.</li>
<li>Plataforma de Contratación del Sector Público (PLACSP), con los contratos de todas las administraciones: ${num(r.placsp?.n)} contratos.</li>
<li>TED (Diario Oficial de la UE): ${fecha(r.ted?.desde)} – ${fecha(r.ted?.hasta)}.</li>
<li>Base de Datos Nacional de Subvenciones (BDNS): ${fecha(r.bdns?.desde)} – ${fecha(r.bdns?.hasta)} (solo publica los últimos cuatro años). Ayudas de la Generalitat (GVA Oberta): ${fecha(r.gva_oberta?.desde)} – ${fecha(r.gva_oberta?.hasta)}.</li>
<li>Control interno de la Sindicatura: ejercicios ${r.control_interno?.desde}–${r.control_interno?.hasta}. Registro de grupos de interés de la Generalitat (REGIA): ${fecha(r.regia?.desde)} – ${fecha(r.regia?.hasta)}.</li>
</ul>
Última actualización de los datos: ${fecha(r.actualizado)}.
</div>
