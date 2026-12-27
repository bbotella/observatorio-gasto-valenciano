---
title: Pagos y caja fija
toc: false
---

<div class="antetitulo">Generalitat Valenciana · Tesorería</div>

# Pagos y caja fija

Consulta los movimientos de gasto, contrasta una partida con el presupuesto y revisa la concentración por proveedor. Las cifras se refieren a los meses completos publicados en cada serie.

<span hidden id="contraste"></span>

```js
import {tesoreria} from "./components/tesoreria.js";
display(await tesoreria());
```

## Qué se puede atribuir a una empresa

Los ficheros de tesorería no proporcionan un NIF fiable para identificar al tercero. Solo se propone un vínculo cuando su nombre normalizado coincide de forma exacta con una denominación que corresponde a una única persona jurídica del directorio. Se mantienen las formas societarias. Si consta endoso, el movimiento queda fuera del detalle por entidad.

Una factura puede tener varias líneas y un pago puede saldar obligaciones de otros ejercicios. Las cantidades publicadas no deben sumarse a los contratos o subvenciones de la misma empresa. Los importes de caja fija tampoco se añaden al total de movimientos.

[Buscar una empresa](./explorar) · [Seguir el origen de una ayuda](./fondos) · [Método de las alertas](./contraste)
