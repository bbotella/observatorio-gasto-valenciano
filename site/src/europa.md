---
title: Fondos europeos
toc: false
---

<div class="antetitulo">Unión Europea · Programas y operaciones</div>

# Fondos europeos

Consulta los proyectos que figuran en los programas valencianos y la participación de entidades de la Comunitat en consorcios de investigación.

```js
import {europa} from "./components/europa.js";
display(await europa());
```

## Cómo se relacionan los registros

El coste subvencionable describe el presupuesto que admite un programa. El porcentaje de cofinanciación indica qué parte puede financiar Europa. Un pago exige comprobar la ejecución y justificación de la operación. Los registros de contratos y subvenciones también pueden recoger una parte de ese mismo proyecto.

```js
import {links} from "./components/ui.js";
display(links(["./fondos?vista=ue","Contratos y ayudas con financiación europea →"],["./investigaciones#sanidad","Investigar Sanidad →"],["./estado","Documentos de origen →"]));
```
