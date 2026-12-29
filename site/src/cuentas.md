---
title: Cuentas municipales y entes
toc: false
---

<div class="antetitulo">Administración local · Presupuesto y rendición</div>

# Cuentas municipales y entes

Consulta qué presupuesto se aprobó, cuánto gasto se reconoció al cierre y cuándo se presentó la cuenta general. Cada fase puede tener un ejercicio y una fuente distintos.

```js
import {cuentas} from "./components/cuentas.js";
display(await cuentas());
```

## Cómo leer las cifras

La comparación por habitante del [mapa](./mapa) usa la serie consolidada de Hacienda, que puede incluir organismos dependientes. Aquí también se muestra el ayuntamiento por separado. Sus cifras individuales permiten cotejar los capítulos de gasto con la [Sindicatura de Comptes](https://www.sindicom.gva.es/detall-i-agregats-de-les-entitats-locals).

Un presupuesto inicial y una liquidación describen fases distintas. Las obligaciones reconocidas recogen el gasto aplicado al ejercicio. Los pagos reflejan la parte satisfecha al cierre. Un hueco puede deberse al calendario de publicación o a una comprobación pendiente.

[Volver al mapa](./mapa) · [Presupuestos y gastos](./presupuestos) · [Procedencia de los datos](./estado#documentos)
