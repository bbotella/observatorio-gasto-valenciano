---
title: Investigaciones por sector
toc: false
---

<div class="antetitulo">Investigaciones · Dossiers</div>

# El gasto por sectores

```js
const revisandoLotes = !(await FileAttachment("data/resumen.json").json()).regcon?.reparto_lotes;
if (revisandoLotes) display(htl.html`<div class="warning"><strong>Proveedores de la Generalitat en revisión.</strong> En contratos de REGCON con varios adjudicatarios se ha podido asignar todo el importe a una sola empresa. Estamos recalculando el reparto. Evita usar por ahora los importes de REGCON por proveedor. Las cifras de PLACSP se calculan por separado.</div>`);
```

Explora qué organismos intervienen, qué entidades figuran en los registros y hasta dónde se pueden seguir las operaciones. Cada tabla permite consultar y descargar su selección.

<div hidden><span id="dana"></span><span id="sanidad"></span><span id="educacion"></span><span id="medios"></span><span id="partidos"></span><span id="deporte"></span><span id="social"></span></div>

```js
import {investigaciones} from "./components/investigaciones.js";
display(await investigaciones());
```

## Cómo se identifica a las entidades

Los registros de actividad permiten seleccionar entidades de un sector. Los datos pueden incluir operaciones con otras finalidades. Cuando el vínculo se basa en el nombre, la ficha permite contrastar la atribución con la documentación de origen. Las ayudas a personas físicas solo aparecen agregadas.

[Comprobar el origen de los datos](./estado) · [Buscar entidades y expedientes](./explorar) · [Consultar el método](./metodologia)
